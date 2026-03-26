from apps.users.resume_text import extract_resume_text_from_path
from ml_engine.parser import ResumeParser, normalize_skill_name
from ml_engine.scorer import CandidateScorer

from .models import ResumeAnalysis

MIN_APPLICATION_SUITABILITY_SCORE = 50
SCORING_VERSION = 2


def build_job_requirements(job):
    return {
        'title': job.title,
        'description': job.description,
        'key_responsibilities': job.key_responsibilities,
        'benefits': job.benefits,
        'required_skills': job.required_skills,
        'preferred_skills': job.preferred_skills,
        'min_experience': job.min_experience,
        'required_education': job.required_education,
    }


def build_score_payload(job, parsed_profile):
    return CandidateScorer().score_candidate(parsed_profile, build_job_requirements(job))


def calculate_suitability_score(job, parsed_profile):
    return build_score_payload(job, parsed_profile)['total_score']


def build_candidate_profile_snapshot(candidate_profile, resume_text=None, persist_profile=False):
    if resume_text is not None:
        parsed_profile = ResumeParser().parse(resume_text or '')
        parsed_profile['resume_text'] = resume_text or ''
        return parsed_profile

    parsed_skills = []
    parsed_education = []
    parsed_experience = 0

    if candidate_profile:
        parsed_skills = candidate_profile.parsed_skills or candidate_profile.skills or []
        if candidate_profile.parsed_education:
            parsed_education = candidate_profile.parsed_education
        elif candidate_profile.education_summary:
            parsed_education = [candidate_profile.education_summary]
        parsed_experience = candidate_profile.parsed_experience_years or candidate_profile.total_experience_years or 0

    has_cached_profile = bool(parsed_skills or parsed_education or parsed_experience)
    if candidate_profile and candidate_profile.resume and not has_cached_profile:
        extracted_resume_text = extract_resume_text_from_path(candidate_profile.resume.path)
        if extracted_resume_text:
            parsed_profile = ResumeParser().parse(extracted_resume_text)
            parsed_profile['resume_text'] = extracted_resume_text

            if persist_profile:
                candidate_profile.parsed_skills = parsed_profile.get('skills', [])
                candidate_profile.parsed_education = parsed_profile.get('education', [])
                candidate_profile.parsed_experience_years = parsed_profile.get('experience_years', 0)
                candidate_profile.skills = parsed_profile.get('skills', [])
                if parsed_profile.get('education'):
                    candidate_profile.education_summary = ' | '.join(parsed_profile['education'][:3])
                candidate_profile.total_experience_years = parsed_profile.get('experience_years', 0)
                candidate_profile.save()

            return parsed_profile

    return {
        'skills': parsed_skills,
        'education': parsed_education,
        'experience_years': parsed_experience,
        'resume_text': '',
    }


DEGREE_SYNONYMS = {
    'mca': ['master of computer application', 'masters in computer application', 'm.c.a'],
    'btech': ['bachelor of technology', 'b.tech', 'b tech'],
    'mtech': ['master of technology', 'm.tech', 'm tech'],
    'be': ['bachelor of engineering', 'b.e', 'b e'],
    'me': ['master of engineering', 'm.e', 'm e'],
    'bca': ['bachelor of computer application', 'b.c.a', 'bca'],
    'mba': ['master of business administration', 'm.b.a', 'mba'],
    'bs': ['bachelor of science', 'b.s', 'b sc', 'bsc'],
    'ms': ['master of science', 'm.s', 'm sc', 'msc'],
    'computer science': ['cs', 'cse', 'computer engineering'],
}


def evaluate_mandatory_criteria(job, parsed_profile):
    required_skills = [str(skill).strip() for skill in (job.required_skills or []) if str(skill).strip()]
    candidate_skills = [str(skill).strip() for skill in (parsed_profile.get('skills', []) or []) if str(skill).strip()]
    candidate_skill_set = {normalize_skill_name(skill) for skill in candidate_skills}
    missing_skills = [skill for skill in required_skills if normalize_skill_name(skill) not in candidate_skill_set]

    detected_experience = int(parsed_profile.get('experience_years', 0) or 0)
    required_experience = int(job.min_experience or 0)
    has_required_experience = detected_experience >= required_experience

    required_education = [str(edu).strip().lower() for edu in (job.required_education or []) if str(edu).strip()]
    detected_education = [str(edu).strip() for edu in (parsed_profile.get('education', []) or []) if str(edu).strip()]
    detected_education_text = ' '.join(detected_education).lower()
    
    missing_education = []
    for req in required_education:
        synonyms = DEGREE_SYNONYMS.get(req, [req])
        # Check if the requirement or any of its synonyms appear in the detected text
        if not any(syn.lower() in detected_education_text for syn in [req] + synonyms):
            missing_education.append(req)

    reasons = []
    if missing_skills:
        reasons.append(f"Missing required skills: {', '.join(missing_skills)}")
    if not has_required_experience:
        reasons.append(
            f"Experience requirement not met: {detected_experience} year(s) found, but {required_experience}+ year(s) required"
        )
    if missing_education:
        reasons.append(f"Required education/degree not found in resume: {', '.join(missing_education)}")

    return {
        'passed': len(reasons) == 0,
        'reasons': reasons,
        'details': {
            'skills': {
                'required': required_skills,
                'detected': candidate_skills,
                'missing': missing_skills,
                'passed': len(missing_skills) == 0,
            },
            'experience': {
                'required_years': required_experience,
                'detected_years': detected_experience,
                'passed': has_required_experience,
            },
            'education': {
                'required': required_education,
                'detected': detected_education,
                'missing': missing_education,
                'passed': len(missing_education) == 0,
            },
        },
    }


def run_application_screening(application, resume_text=None):
    content = resume_text
    if content is None:
        content = extract_resume_text_from_path(application.resume.path)

    if not (content or '').strip():
        raise ValueError('Resume text extraction returned no readable content.')

    parsed_profile = ResumeParser().parse(content)
    parsed_profile['resume_text'] = content

    analysis, _ = ResumeAnalysis.objects.update_or_create(
        application=application,
        defaults={
            'parsed_skills': parsed_profile.get('skills', []),
            'parsed_education': parsed_profile.get('education', []),
            'experience_detected': parsed_profile.get('experience_years', 0),
            'extracted_text': content[:5000],
        },
    )
    application.analysis = analysis

    screening_result = evaluate_mandatory_criteria(application.job, parsed_profile)
    score_payload = build_score_payload(application.job, parsed_profile)
    application.suitability_score = score_payload['total_score']
    application.status = 'Accepted' if screening_result['passed'] else 'Rejected'
    application.rejection_reasons = screening_result['reasons']
    application.screening_details = {
        **screening_result['details'],
        'scoring_version': SCORING_VERSION,
        'score_breakdown': score_payload['breakdown'],
        'candidate_skills': score_payload['candidate_skills'],
        'resume_text_sample': content[:500],
    }
    application.save(update_fields=['suitability_score', 'status', 'rejection_reasons', 'screening_details'])

    return {
        'application': application,
        'parsed_profile': parsed_profile,
        'screening_result': screening_result,
        'score_payload': score_payload,
        'content': content,
    }


def application_needs_backfill(application):
    details = application.screening_details or {}
    has_analysis = hasattr(application, 'analysis')
    screening_incomplete = (
        application.status == 'In-Process'
        or bool(details.get('error'))
        or not has_analysis
    )
    return (
        details.get('scoring_version') != SCORING_VERSION
        or (application.suitability_score <= 0 and screening_incomplete)
        or (details.get('score_breakdown') is None and application.suitability_score > 0)
        or (details.get('candidate_skills') is None and application.suitability_score > 0)
        or screening_incomplete
    )


def backfill_application_screening(applications):
    refreshed = []

    for application in applications:
        if application_needs_backfill(application):
            try:
                run_application_screening(application)
            except Exception as exc:
                application.status = 'In-Process'
                application.rejection_reasons = []
                application.screening_details = {
                    'error': 'Automatic screening failed',
                    'detail': str(exc)[:200],
                }
                application.save(update_fields=['status', 'rejection_reasons', 'screening_details'])
        refreshed.append(application)

    return refreshed
