import sys
import os
import pandas as pd
import json

# Absolute paths to avoid any confusion
BASE_DIR = r"c:\Users\ADMIN\Desktop\Recruitment AI_"
DATASET_PATH = os.path.join(BASE_DIR, "datasets", "resume_matching_data.csv")

sys.path.append(BASE_DIR)

try:
    from ml_engine.parser import ResumeParser
    from ml_engine.scorer import CandidateScorer
except ImportError as e:
    print(f"Import Error: {e}")
    sys.exit(1)

def test_on_real_data():
    print(f"Loading data from: {DATASET_PATH}")
    if not os.path.exists(DATASET_PATH):
        print("Data file not found!")
        return

    try:
        df = pd.read_csv(DATASET_PATH)
        print(f"Loaded dataset with {len(df)} rows.")
        
        # Pick a sample
        resume_row = df.iloc[5]
        resume_text = str(resume_row['Resume_str'])
        category = resume_row['Category']

        print(f"Evaluating Resume for Category: {category}")
        
        parser = ResumeParser()
        scorer = CandidateScorer()

        # Extract features
        profile = parser.parse(resume_text)
        print("\n[EXTRACTED FEATURES]")
        print(json.dumps(profile, indent=2))

        # Define job requirement
        job_req = {
            "required_skills": ["Python", "Java", "Management", "API"],
            "min_experience": 3,
            "required_education": ["Bachelor", "Degree"]
        }

        # Score
        score = scorer.calculate_score(profile, job_req)
        print(f"\n[JOB MATCH SCORE]: {score}%")
        
    except Exception as e:
        print(f"An error occurred: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_on_real_data()
