import os
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import MAX_FILE_BYTES, ai_response, create_app, local_answer, local_guide, study_context
from note_format import organize_notes
from study_features import validate_questions


NOTES = ('Photosynthesis converts light energy into chemical energy. '
         'Chlorophyll absorbs light in the chloroplasts of plant cells. '
         'The Calvin cycle helps build sugars using chemical energy.')


class StudyAppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'OPENAI_API_KEY': '', 'OLLAMA_MODEL': ''})
        self.env.start()
        self.app = create_app(Path(self.temp.name) / 'test.sqlite3')
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_home_and_save(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        result = self.client.post('/notes', data={'title': 'Biology', 'body': NOTES}, follow_redirects=True)
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'Local study mode', result.data)
        self.assertIn(b'Biology', self.client.get('/').data)
        answer = self.client.post('/notes/1', data={'question': 'What does chlorophyll absorb?'})
        self.assertIn(b'Chlorophyll absorbs light', answer.data)

    def test_text_upload(self):
        result = self.client.post('/notes', data={'title': 'Upload', 'file': (BytesIO(NOTES.encode()), 'notes.txt')}, follow_redirects=True)
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'View original extracted text', result.data)

    def test_invalid_input(self):
        self.assertEqual(self.client.post('/notes', data={'title': 'Short', 'body': 'hi'}).status_code, 400)
        self.assertEqual(self.client.get('/notes/999').status_code, 404)

    def test_delete_requires_confirmation(self):
        self.client.post('/notes', data={'title': 'First set', 'body': NOTES})
        self.client.post('/notes', data={'title': 'Second set', 'body': NOTES})
        self.assertIn(b'Delete', self.client.get('/').data)
        self.assertIn(b'Delete permanently', self.client.get('/notes/1/delete').data)
        self.assertEqual(self.client.get('/notes/1').status_code, 200)
        self.assertEqual(self.client.post('/notes/1/delete').status_code, 302)
        self.assertEqual(self.client.get('/notes/1').status_code, 404)
        self.assertEqual(self.client.get('/notes/2').status_code, 200)
        self.assertEqual(self.client.post('/notes/999/delete').status_code, 404)

    def test_quiz_dashboard_and_map(self):
        self.client.post('/notes', data={'title': 'Biology', 'body': NOTES})
        self.assertEqual(self.client.get('/dashboard').status_code, 200)
        self.assertIn(b'Mind map', self.client.get('/notes/1/mind-map').data)
        generated = self.client.post('/notes/1/quiz/generate')
        self.assertEqual(generated.status_code, 302)
        self.assertEqual(self.client.get('/quiz/1').status_code, 200)
        with closing(sqlite3.connect(self.app.config['DATABASE'])) as connection:
            questions = json.loads(connection.execute('SELECT questions FROM quizzes WHERE id = 1').fetchone()[0])
        answers = {'answer_' + str(i): str(q['correct']) for i, q in enumerate(questions)}
        self.assertEqual(self.client.post('/quiz/1', data={}).status_code, 400)
        result = self.client.post('/quiz/1', data=answers)
        self.assertIn(f'{len(questions)}/{len(questions)} correct'.encode(), result.data)
        self.assertIn(b'Biology', self.client.get('/dashboard').data)
        self.client.post('/notes/1/delete')
        self.assertEqual(self.client.get('/quiz/1').status_code, 404)
        with closing(sqlite3.connect(self.app.config['DATABASE'])) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM attempts').fetchone()[0], 0)

    def test_quiz_validation(self):
        self.assertIsNone(validate_questions({'questions': [{'question': 'Bad', 'options': ['A', 'B'], 'correct': 8}]}))
        question = {'question': 'What?', 'options': ['A', 'B'], 'correct': 0, 'explanation': 'A is correct.'}
        self.assertEqual(len(validate_questions({'questions': [question, question]})), 2)

    def test_file_size_limit(self):
        reader = Mock(return_value=SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: NOTES)]))
        with patch.dict(sys.modules, {'pypdf': SimpleNamespace(PdfReader=reader)}):
            result = self.client.post('/notes', data={'title': 'Large PDF', 'file': (BytesIO(b'x' * (6 * 1024 * 1024)), 'notes.pdf')})
        self.assertEqual(result.status_code, 302)
        result.request.input_stream.close()
        reader.assert_called_once()
        result = self.client.post('/notes', data={'title': 'Too large', 'file': (BytesIO(b'x' * (MAX_FILE_BYTES + 1)), 'notes.pdf')})
        self.assertIn(b'25 MB or less', result.data)
        result.request.input_stream.close()

    def test_long_notes_and_late_question(self):
        body = ('Ordinary lecture material about plants. ' * 1000 +
                'The zephyrmeter measures atmospheric wind speed.')
        result = self.client.post('/notes', data={'title': 'Long notes', 'body': body}, follow_redirects=True)
        self.assertEqual(result.status_code, 200)
        self.assertIn(b'zephyrmeter', result.data)
        answer = self.client.post('/notes/1', data={'question': 'What does the zephyrmeter measure?'})
        self.assertIn(b'zephyrmeter', answer.data)
        context = study_context(body, 'What does the zephyrmeter measure?')
        self.assertIn('zephyrmeter', context)
        self.assertLess(len(context), len(body))

    def test_organized_notes(self):
        body = 'Aim\n- Measure distance.\nCode\n#include <iostream>\nint main() {\n  return 0;\n}\nConclusion\nThe meter works.'
        sections = organize_notes(body)
        self.assertEqual([s['title'] for s in sections], ['Aim', 'Code', 'Conclusion'])
        self.assertTrue(any(b['kind'] == 'code' for b in sections[1]['blocks']))
        result = self.client.post('/notes', data={'title': 'Formatted', 'body': body}, follow_redirects=True)
        self.assertIn(b'Organized notes', result.data)
        self.assertIn(b'View original extracted text', result.data)

    def test_local_tools(self):
        self.assertTrue(local_guide(NOTES)['summary'])
        self.assertTrue(local_guide(NOTES)['cards'])
        self.assertIn('could not find', local_answer(NOTES, 'quantum submarine'))

    def test_ollama_answer(self):
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3:1.7b'}):
            with patch('urllib.request.urlopen', return_value=BytesIO(b'{"message":{"content":"Light"}}')) as call:
                self.assertEqual(ai_response(NOTES, 'What does it absorb?'), 'Light')
                self.assertIn('127.0.0.1:11434', call.call_args.args[0].full_url)

    def test_ollama_fallback(self):
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3:1.7b'}):
            with patch('urllib.request.urlopen', side_effect=OSError('not running')):
                self.assertIsNone(ai_response(NOTES))


if __name__ == '__main__':
    unittest.main()
