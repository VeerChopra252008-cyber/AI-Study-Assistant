import re


HEADINGS = {
    'aim', 'objective', 'objectives', 'introduction', 'overview',
    'components required', 'working principle', 'circuit connections',
    'procedure', 'observations', 'troubleshooting', 'applications',
    'conclusion', 'references', 'output', 'input', 'examples', 'example',
    'advantages', 'disadvantages', 'syntax', 'program', 'arduino code',
    'code', 'theory', 'questions', 'answers',
}
LIST_MARKER = re.compile(r'^(?:[-*•▪]|\d+[.)]|[a-zA-Z][.)])\s+')
CODE_LINE = re.compile(
    r'^(?:#(?:include|define|pragma)\b|using\s+namespace\b|'
    r'(?:class|struct)\s+\w+.*[{:;]|(?:public|private|protected)\s*:|'
    r'(?:int|float|double|void|char|bool|auto|const|unsigned|return|cout|cin)\b.*[;{]|'
    r'[{};]+\s*$|//|\w+\s*(?:\.|\(|=).*;\s*$)'
)


def organize_notes(text):
    """Group extracted lines for display without changing the stored original."""
    sections = []
    section = {'title': 'Study notes', 'blocks': []}
    sections.append(section)
    prose = []
    code = []

    def flush_prose():
        if prose:
            joined = ' '.join(prose)
            for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])', joined):
                if sentence.strip():
                    section['blocks'].append({'kind': 'point', 'text': sentence.strip()})
            prose.clear()

    def flush_code():
        if code:
            section['blocks'].append({'kind': 'code', 'text': '\n'.join(code).strip('\n')})
            code.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush_prose()
            if code:
                code.append('')
            continue
        heading = line.rstrip(':').strip()
        markdown = re.match(r'^#{1,4}\s+(.+)$', line)
        if markdown:
            heading = markdown.group(1).strip()
        if heading.lower() in HEADINGS or markdown:
            flush_prose()
            flush_code()
            if not section['blocks']:
                section['title'] = heading
            else:
                section = {'title': heading, 'blocks': []}
                sections.append(section)
            continue
        if CODE_LINE.match(line) or (code and (raw.startswith((' ', '\t')) or line.startswith(('}', ')')))):
            flush_prose()
            code.append(raw.rstrip())
            continue
        flush_code()
        if LIST_MARKER.match(line):
            flush_prose()
            prose.append(LIST_MARKER.sub('', line, count=1))
            flush_prose()
        elif prose and (prose[-1].endswith(('.', '!', '?', ':')) or
                        (len(prose[-1]) < 45 and line[0].isupper())):
            flush_prose()
            prose.append(line)
        else:
            prose.append(line)
    flush_prose()
    flush_code()
    return [s for s in sections if s['blocks']]
