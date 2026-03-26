import re

from ml_engine.parser import DEFAULT_SKILLS, normalize_skill_name


class CandidateScorer:
    BASE_WEIGHTS = {
        "required_skills": 45,
        "preferred_skills": 15,
        "experience": 15,
        "education": 10,
        "jd_context": 15,
    }

    def __init__(self):
        self.skill_catalog = tuple(DEFAULT_SKILLS)

    def _clean_items(self, values):
        return [str(value).strip() for value in (values or []) if str(value).strip()]

    def _normalized_skill_set(self, values):
        return {normalize_skill_name(value) for value in self._clean_items(values)}

    def _extract_catalog_skills(self, text):
        detected = []
        seen = set()
        source_text = text or ""

        for skill in sorted(self.skill_catalog, key=len, reverse=True):
            pattern = re.compile(rf'(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])', re.IGNORECASE)
            match = pattern.search(source_text)
            if not match:
                continue

            canonical = normalize_skill_name(match.group(0))
            if canonical in seen:
                continue

            seen.add(canonical)
            detected.append(match.group(0).strip())

        return detected

    def _education_score(self, required_education, candidate_profile):
        required = [item.lower() for item in self._clean_items(required_education)]
        if not required:
            return None

        education_text_parts = self._clean_items(candidate_profile.get("education", []))
        education_text_parts.append(str(candidate_profile.get("resume_text") or ""))
        education_text = " ".join(education_text_parts).lower()

        matched = [item for item in required if item in education_text]
        score = len(matched) / len(required) if required else 0.0
        return {
            "score_ratio": score,
            "matched": matched,
            "required": required,
            "missing": [item for item in required if item not in matched],
        }

    def _experience_score(self, min_experience, candidate_profile):
        required_years = int(min_experience or 0)
        if required_years <= 0:
            return None

        detected_years = int(candidate_profile.get("experience_years", 0) or 0)
        return {
            "score_ratio": min(detected_years / required_years, 1.0),
            "required_years": required_years,
            "detected_years": detected_years,
        }

    def _skill_score(self, required_skills, candidate_skills):
        required = self._normalized_skill_set(required_skills)
        if not required:
            return None

        matched = sorted(required.intersection(candidate_skills))
        return {
            "score_ratio": len(matched) / len(required),
            "required": sorted(required),
            "matched": matched,
            "missing": sorted(required.difference(matched)),
        }

    def _jd_context_score(self, job_requirements, candidate_skills):
        job_text = " ".join(
            str(value or "")
            for value in (
                job_requirements.get("title"),
                job_requirements.get("description"),
                job_requirements.get("key_responsibilities"),
                job_requirements.get("benefits"),
            )
        )
        jd_skills = self._normalized_skill_set(self._extract_catalog_skills(job_text))
        jd_skills -= self._normalized_skill_set(job_requirements.get("required_skills", []))
        jd_skills -= self._normalized_skill_set(job_requirements.get("preferred_skills", []))

        if not jd_skills:
            return None

        matched = sorted(jd_skills.intersection(candidate_skills))
        return {
            "score_ratio": len(matched) / len(jd_skills),
            "job_keywords": sorted(jd_skills),
            "matched": matched,
            "missing": sorted(jd_skills.difference(matched)),
        }

    def score_candidate(self, candidate_profile, job_requirements):
        candidate_skills = self._normalized_skill_set(candidate_profile.get("skills", []))
        candidate_skills.update(
            self._normalized_skill_set(
                self._extract_catalog_skills(str(candidate_profile.get("resume_text") or ""))
            )
        )

        breakdown = {
            "required_skills": self._skill_score(job_requirements.get("required_skills", []), candidate_skills),
            "preferred_skills": self._skill_score(job_requirements.get("preferred_skills", []), candidate_skills),
            "experience": self._experience_score(job_requirements.get("min_experience", 0), candidate_profile),
            "education": self._education_score(job_requirements.get("required_education", []), candidate_profile),
            "jd_context": self._jd_context_score(job_requirements, candidate_skills),
        }

        active_components = {
            name: details
            for name, details in breakdown.items()
            if details is not None
        }

        total_weight = sum(self.BASE_WEIGHTS[name] for name in active_components)
        if total_weight <= 0:
            return {
                "total_score": 0.0,
                "active_weight": 0,
                "breakdown": breakdown,
                "candidate_skills": sorted(candidate_skills),
            }

        weighted_score = 0.0
        for name, details in active_components.items():
            component_weight = self.BASE_WEIGHTS[name]
            component_score = max(min(float(details.get("score_ratio", 0.0)), 1.0), 0.0)
            details["weight"] = component_weight
            details["weighted_score"] = round((component_score * component_weight / total_weight) * 100, 2)
            weighted_score += component_score * component_weight

        total_score = round((weighted_score / total_weight) * 100, 2)
        return {
            "total_score": total_score,
            "active_weight": total_weight,
            "breakdown": breakdown,
            "candidate_skills": sorted(candidate_skills),
        }

    def calculate_score(self, candidate_profile, job_requirements):
        return self.score_candidate(candidate_profile, job_requirements)["total_score"]

if __name__ == "__main__":
    # Example logic
    scorer = CandidateScorer()
    mock_profile = {
        "skills": ["Python", "Django", "SQL"],
        "education": ["B.Tech in Computer Science"],
        "experience_years": 3,
        "certifications": ["AWS Certified Cloud Practitioner"]
    }
    mock_job = {
        "required_skills": ["Python", "Django", "React"],
        "min_experience": 2,
        "required_education": ["Bachelor", "B.Tech"]
    }
    
    score = scorer.calculate_score(mock_profile, mock_job)
    print(f"Match Score: {score}/100")
