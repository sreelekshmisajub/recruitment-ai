import re
import pandas as pd
import os

try:
    import spacy
    from spacy.matcher import PhraseMatcher
    SPACY_IMPORT_ERROR = None
except Exception as exc:  # pragma: no cover - environment-specific dependency failures
    spacy = None
    PhraseMatcher = None
    SPACY_IMPORT_ERROR = exc


SKILL_SECTION_HEADINGS = (
    'skills',
    'technical skills',
    'key skills',
    'core skills',
    'core competencies',
    'competencies',
    'technology stack',
    'tech stack',
    'technologies',
    'tools',
)

SECTION_STOP_HEADINGS = (
    'experience',
    'professional experience',
    'work experience',
    'projects',
    'project',
    'education',
    'certifications',
    'certification',
    'summary',
    'objective',
    'profile',
    'internship',
    'internships',
    'achievements',
    'languages',
    'contact',
)

SKILL_ALIASES = {
    'ml': 'machine learning',
    'machine learning': 'machine learning',
    'nlp': 'natural language processing',
    'natural language processing': 'natural language processing',
    'rest api': 'api',
    'rest apis': 'api',
}

DEFAULT_SKILLS = [
    "Python", "Java", "C++", "JavaScript", "SQL", "React", "Angular", "Django",
    "Flask", "Pandas", "NumPy", "Scikit-Learn", "TensorFlow", "PyTorch",
    "AWS", "Docker", "Kubernetes", "Git", "Machine Learning", "Data Science",
    "Natural Language Processing", "NLP", "ML", "API", "REST", "PostgreSQL", "MongoDB",
    "HTML", "CSS", "TypeScript", "Node.js", "Express", "Redux", "GraphQL",
    "Management", "Leadership", "Marketing", "Sales", "HR", "Project Management"
]


def normalize_skill_name(skill):
    cleaned = re.sub(r'\s+', ' ', str(skill or '').strip().lower())
    return SKILL_ALIASES.get(cleaned, cleaned)


class ResumeParser:
    def __init__(self, model_name="en_core_web_sm"):
        self.skill_catalog = list(DEFAULT_SKILLS)
        self.nlp = None
        self.matcher = None

        if spacy is not None:
            try:
                self.nlp = spacy.load(model_name)
            except OSError:
                # Fall back to a blank English pipeline so resume parsing still works
                # even if the spaCy model is not installed in the environment.
                print(f"Warning: {model_name} not found. Falling back to blank English pipeline.")
                self.nlp = spacy.blank("en")
            except Exception as exc:
                print(f"Warning: spaCy pipeline unavailable. Falling back to regex skill parsing. ({exc})")
        else:
            print(f"Warning: spaCy import unavailable. Falling back to regex skill parsing. ({SPACY_IMPORT_ERROR})")

        if self.nlp is not None and PhraseMatcher is not None:
            self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        self._load_skill_patterns()

    def _load_skill_patterns(self):
        if not self.matcher or not self.nlp:
            return

        patterns = [self.nlp.make_doc(text.lower()) for text in self.skill_catalog]
        self.matcher.add("SKILLS", patterns)

    def _extract_skills_with_regex(self, text):
        skills = []
        seen = set()
        source_text = text or ''

        for skill in sorted(self.skill_catalog, key=len, reverse=True):
            pattern = re.compile(rf'(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])', re.IGNORECASE)
            match = pattern.search(source_text)
            if not match:
                continue

            normalized = match.group(0).strip()
            canonical = normalize_skill_name(normalized)
            if canonical in seen:
                continue

            seen.add(canonical)
            skills.append(normalized)

        return skills

    def _normalize_heading(self, value):
        cleaned = re.sub(r'[^a-zA-Z ]+', ' ', (value or '').strip().lower())
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned

    def _extract_skill_section_text(self, text):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            return ''

        collecting = False
        section_lines = []

        for raw_line in lines:
            line = raw_line.strip()
            heading = self._normalize_heading(line.rstrip(':'))

            if heading in SKILL_SECTION_HEADINGS:
                collecting = True
                continue

            inline_heading_matched = False
            for section_heading in SKILL_SECTION_HEADINGS:
                prefix = f'{section_heading}:'
                if heading.startswith(section_heading) and (
                    self._normalize_heading(line).startswith(prefix)
                    or line.lower().startswith(prefix)
                ):
                    collecting = True
                    inline_heading_matched = True
                    inline_content = line.split(':', 1)[1].strip()
                    if inline_content:
                        section_lines.append(inline_content)
                    break
            if inline_heading_matched:
                continue

            if collecting and heading in SECTION_STOP_HEADINGS:
                break

            if collecting:
                section_lines.append(line)

        return '\n'.join(section_lines).strip()

    def _extract_skills_from_fragment(self, text):
        if not text:
            return []

        if not self.nlp or not self.matcher:
            return self._extract_skills_with_regex(text)

        doc = self.nlp(text)
        matches = self.matcher(doc)
        skills = []
        seen = set()
        for match_id, start, end in matches:
            span = doc[start:end]
            normalized = span.text.strip()
            canonical = normalize_skill_name(normalized)

            if canonical not in seen:
                seen.add(canonical)
                skills.append(normalized)
        return skills

    def _extract_uppercase_skill_runs(self, line):
        if not line:
            return []

        if not self.nlp or not self.matcher:
            return []

        doc = self.nlp(line)
        matches = list(self.matcher(doc))
        if not matches:
            return []

        grouped = []
        current_group = []
        current_start = None
        current_end = None

        for _match_id, start, end in matches:
            span = doc[start:end]
            start_char = span.start_char
            end_char = span.end_char

            if not current_group:
                current_group = [span]
                current_start = start_char
                current_end = end_char
                continue

            between = line[current_end:start_char]
            if re.fullmatch(r'[\s,|/&+-]+', between or ''):
                current_group.append(span)
                current_end = end_char
            else:
                grouped.append((current_group, current_start, current_end))
                current_group = [span]
                current_start = start_char
                current_end = end_char

        if current_group:
            grouped.append((current_group, current_start, current_end))

        skills = []
        seen = set()
        for spans, start_char, end_char in grouped:
            if len(spans) < 2:
                continue

            segment = line[start_char:end_char].strip()
            if '(' in segment or ')' in segment:
                continue

            letters_only = ''.join(ch for ch in segment if ch.isalpha())
            if not letters_only or letters_only != letters_only.upper():
                continue

            for span in spans:
                normalized = span.text.strip()
                canonical = normalize_skill_name(normalized)
                if canonical not in seen:
                    seen.add(canonical)
                    skills.append(normalized)

        return skills

    def _is_skill_list_line(self, line, matched_skills):
        if not line or not matched_skills:
            return False

        if len(line) > 120:
            return False

        reduced = f" {line.lower()} "
        for skill in matched_skills:
            reduced = reduced.replace(f" {skill.lower()} ", " ")
            reduced = reduced.replace(skill.lower(), " ")

        reduced = re.sub(r'[^a-zA-Z ]+', ' ', reduced)
        leftover_words = [
            word for word in re.findall(r'[A-Za-z]{2,}', reduced)
            if word.lower() not in {'skills', 'technical', 'core', 'key', 'stack', 'tools', 'technologies'}
        ]

        return len(leftover_words) <= 1

    def extract_skills(self, text):
        skills = []
        seen = set()
        section_text = self._extract_skill_section_text(text)
        section_skills = self._extract_skills_from_fragment(section_text)
        full_resume_skills = self._extract_skills_from_fragment(text)

        for raw_line in text.splitlines():
            line = raw_line.strip()
            for skill in self._extract_uppercase_skill_runs(line):
                canonical = normalize_skill_name(skill)
                if canonical not in seen:
                    seen.add(canonical)
                    skills.append(skill)

        for source in (section_skills, full_resume_skills):
            for skill in source:
                canonical = normalize_skill_name(skill)
                if canonical not in seen:
                    seen.add(canonical)
                    skills.append(skill)

        return skills

    def extract_education(self, text):
        # Look for keywords and common degree abbreviations
        edu_keywords = ["Bachelor", "Master", "PhD", "Doctorate", "University", "College", "Institute", "School", "Degree", "B.Tech", "M.Tech", "B.E", "M.E", "MBA", "BCA", "MCA"]
        found_edu = []
        lines = text.split("\n")
        for line in lines:
            if any(keyword.lower() in line.lower() for keyword in edu_keywords):
                found_edu.append(line.strip()[:200]) # Truncate long lines
        return list(set(found_edu))[:5] # Return top 5 unique lines

    def extract_experience(self, text):
        # Simple regex to find years of experience mentions
        exp_patterns = [
            r'(\d+)\+?\s*years?\s*of\s*experience',
            r'(\d+)\+?\s*years?\s*exp',
            r'experience\s*:\s*(\d+)\+?\s*years?',
            r'(\d+)\s*years'
        ]
        years = 0
        for pattern in exp_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                years = max(years, int(match.group(1)))
        return years

    def extract_certifications(self, text):
        cert_keywords = ["Certified", "Certification", "Certificate", "AWS Certified", "PMP", "CompTIA", "Cisco", "Associate"]
        found_certs = []
        lines = text.split("\n")
        for line in lines:
            if any(keyword.lower() in line.lower() for keyword in cert_keywords):
                found_certs.append(line.strip()[:200])
        return list(set(found_certs))[:5]

    def parse(self, text):
        if not text or not isinstance(text, str):
            return {"skills": [], "education": [], "experience_years": 0, "certifications": []}
        return {
            "skills": self.extract_skills(text),
            "education": self.extract_education(text),
            "experience_years": self.extract_experience(text),
            "certifications": self.extract_certifications(text)
        }

if __name__ == "__main__":
    # Test with real data
    dataset_path = r"c:\Users\ADMIN\Desktop\Recruitment AI_\datasets\resume_matching_data.csv"
    if os.path.exists(dataset_path):
        df = pd.read_csv(dataset_path)
        sample_resume = df.iloc[0]['Resume_str']
        parser = ResumeParser()
        print("--- Extracted Profile ---")
        import json
        profile = parser.parse(sample_resume)
        print(json.dumps(profile, indent=4))
    else:
        print("Dataset not found at", dataset_path)
