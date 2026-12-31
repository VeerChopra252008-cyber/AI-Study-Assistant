import json
import random
from datetime import date, timedelta

from flask import abort, redirect, render_template, request, url_for

from note_format import organize_notes


def initialize_features(connection):
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS study_days (
            note_id INTEGER NOT NULL, day TEXT NOT NULL DEFAULT (date('now')),
            PRIMARY KEY (note_id, day)
        );
        CREATE TABLE IF NOT EXISTS quizzes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, note_id INTEGER NOT NULL,
            questions TEXT NOT NULL, mode TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, quiz_id INTEGER NOT NULL,
            score INTEGER NOT NULL, total INTEGER NOT NULL,
            created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    """)
    connection.commit()


def remove_features(connection, note_id):
    connection.execute('DELETE FROM attempts WHERE quiz_id IN (SELECT id FROM quizzes WHERE note_id = ?)', (note_id,))
    connection.execute('DELETE FROM quizzes WHERE note_id = ?', (note_id,))
    connection.execute('DELETE FROM study_days WHERE note_id = ?', (note_id,))


def record_study(connection, note_id):
    connection.execute("INSERT OR IGNORE INTO study_days (note_id) VALUES (?)", (note_id,))
    connection.commit()


def validate_questions(data):
    if not isinstance(data, dict) or not isinstance(data.get('questions'), list):
        return None
    result = []
    for item in data['questions'][:8]:
        if not isinstance(item, dict):
            continue
        question, options = item.get('question'), item.get('options')
        correct, explanation = item.get('correct'), item.get('explanation')
        if (not isinstance(question, str) or not question.strip() or
            not isinstance(options, list) or not 2 <= len(options) <= 5 or
            not all(isinstance(o, str) and o.strip() for o in options) or
            len(set(options)) != len(options) or type(correct) is not int or
            not 0 <= correct < len(options) or not isinstance(explanation, str)):
            continue
        result.append({'question': question, 'options': options, 'correct': correct, 'explanation': explanation})
    return result if len(result) >= 2 else None


def fallback_questions(text, guide, word_function):
    vocabulary = list(dict.fromkeys(w for w in word_function(text) if len(w) >= 4))
    questions = []
    for card in guide.get('cards', []):
        answer = card['answer'].strip()
        distractors = sorted((w for w in vocabulary if w.lower() != answer.lower()),
                             key=lambda w: abs(len(w) - len(answer)))[:3]
        if not distractors:
            continue
        options = [answer] + distractors
        random.shuffle(options)
        questions.append({'question': card['question'], 'options': options,
                          'correct': options.index(answer), 'explanation': 'Answer from your study guide: ' + answer})
    return questions


def mind_map(title, text):
    sections = organize_notes(text)
    branches = []
    for section in sections[:12]:
        points = [b['text'] for b in section['blocks'] if b['kind'] == 'point'][:6]
        if not points:
            continue
        if len(sections) == 1 and section['title'] == 'Study notes':
            for point in points:
                branches.append({'title': point[:55] + ('…' if len(point) > 55 else ''), 'points': [point]})
        else:
            branches.append({'title': section['title'], 'points': points})
    return {'title': title, 'branches': branches}


def register_features(app, db, feature_json, local_guide, words):
    def get_note(note_id):
        note = db().execute('SELECT * FROM notes WHERE id = ?', (note_id,)).fetchone()
        if not note:
            abort(404)
        return note

    @app.route('/dashboard')
    def dashboard():
        conn = db()
        sets = conn.execute('SELECT COUNT(*) FROM notes').fetchone()[0]
        attempts = conn.execute('SELECT COUNT(*), COALESCE(SUM(score), 0), COALESCE(SUM(total), 0) FROM attempts').fetchone()
        recent = conn.execute('''SELECT a.score, a.total, a.created, n.title
            FROM attempts a JOIN quizzes q ON q.id = a.quiz_id JOIN notes n ON n.id = q.note_id
            ORDER BY a.id DESC LIMIT 10''').fetchall()
        today = date.fromisoformat(conn.execute("SELECT date('now')").fetchone()[0])
        days = [today - timedelta(days=i) for i in range(6, -1, -1)]
        activity = {row['day']: row['count'] for row in conn.execute(
            'SELECT day, COUNT(*) AS count FROM study_days WHERE day >= ? GROUP BY day', (days[0].isoformat(),))}
        week = [{'label': day.strftime('%a'), 'date': day.isoformat(), 'count': activity.get(day.isoformat(), 0)} for day in days]
        maximum = max(1, *(d['count'] for d in week))
        accuracy = round(100 * attempts[1] / attempts[2]) if attempts[2] else None
        return render_template('dashboard.html', sets=sets, attempts=attempts[0], accuracy=accuracy,
                               recent=recent, week=week, maximum=maximum)

    @app.route('/notes/<int:note_id>/quiz')
    def quiz_home(note_id):
        note = get_note(note_id)
        quiz = db().execute('SELECT * FROM quizzes WHERE note_id = ? ORDER BY id DESC LIMIT 1', (note_id,)).fetchone()
        return render_template('quiz_home.html', note=note, quiz=quiz)

    @app.route('/notes/<int:note_id>/quiz/generate', methods=['POST'])
    def generate_quiz(note_id):
        note = get_note(note_id)
        instruction = ('Create 5 multiple-choice questions using only the notes. Return JSON with a questions array. '
                       'Each question has question (string), options (4 distinct strings), correct (zero-based index), '
                       'and explanation (string).')
        questions = validate_questions(feature_json(note['body'], instruction))
        mode = 'AI generated' if questions else 'Local practice'
        if not questions:
            questions = fallback_questions(note['body'], local_guide(note['body']), words)
        if len(questions) < 2:
            return render_template('quiz_home.html', note=note, quiz=None,
                                   error='Add more detailed notes to generate at least two questions.'), 400
        cursor = db().execute('INSERT INTO quizzes (note_id, questions, mode) VALUES (?, ?, ?)',
                              (note_id, json.dumps(questions), mode))
        db().commit()
        record_study(db(), note_id)
        return redirect(url_for('take_quiz', quiz_id=cursor.lastrowid))

    @app.route('/quiz/<int:quiz_id>', methods=['GET', 'POST'])
    def take_quiz(quiz_id):
        quiz = db().execute('SELECT * FROM quizzes WHERE id = ?', (quiz_id,)).fetchone()
        if not quiz:
            abort(404)
        note = get_note(quiz['note_id'])
        questions = json.loads(quiz['questions'])
        if request.method == 'POST':
            selected = []
            for i, question in enumerate(questions):
                try:
                    choice = int(request.form.get('answer_' + str(i), ''))
                except ValueError:
                    abort(400)
                if not 0 <= choice < len(question['options']):
                    abort(400)
                selected.append(choice)
            score = sum(choice == q['correct'] for choice, q in zip(selected, questions))
            cursor = db().execute('INSERT INTO attempts (quiz_id, score, total) VALUES (?, ?, ?)',
                                  (quiz_id, score, len(questions)))
            db().commit()
            record_study(db(), note['id'])
            return render_template('quiz_result.html', note=note, questions=questions,
                                   selected=selected, score=score, total=len(questions))
        return render_template('quiz.html', note=note, quiz=quiz, questions=questions)

    @app.route('/notes/<int:note_id>/mind-map')
    def view_mind_map(note_id):
        note = get_note(note_id)
        return render_template('mind_map.html', note=note, map=mind_map(note['title'], note['body']))
