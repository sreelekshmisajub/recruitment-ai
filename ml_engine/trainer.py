import pandas as pd
import numpy as np
import os
import joblib
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report

class SuitabilityModel:
    def __init__(self, dataset_path=None):
        self.dataset_path = dataset_path or r"c:\Users\ADMIN\Desktop\Recruitment AI_\datasets\processed_recruitment_data.csv"
        self.model_path = r"c:\Users\ADMIN\Desktop\Recruitment AI_\ml_engine\artifacts\suitability_model.joblib"
        self.model = None

    def train(self):
        if not os.path.exists(self.dataset_path):
            print(f"Dataset not found at {self.dataset_path}")
            return False

        print("Loading dataset for training...")
        df = pd.read_csv(self.dataset_path)
        
        # Features required: skill_match_percentage, experience_level, assessment_score, education_match
        # Based on dataset inspection, we use: skill_match, experience_years, assessment_score, education_score
        # and 'selected' as the target
        
        feature_cols = ['skill_match', 'experience_years', 'aptitude_score', 'personality_score']
        target_col = 'selected'

        # Ensure all columns exist
        missing = [col for col in feature_cols + [target_col] if col not in df.columns]
        if missing:
            print(f"Missing columns in dataset: {missing}")
            # Fallback handling: find similar columns or error out
            return False

        X = df[feature_cols]
        y = df[target_col]

        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

        print("Training Random Forest Classifier...")
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self.model.fit(X_train, y_train)

        y_pred = self.model.predict(X_test)
        print(f"Model Accuracy: {accuracy_score(y_test, y_pred):.2f}")
        
        # Save model
        os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
        joblib.dump(self.model, self.model_path)
        print(f"Model saved to {self.model_path}")
        return True

    def load_model(self):
        if os.path.exists(self.model_path):
            self.model = joblib.load(self.model_path)
            return True
        return False

    def predict_suitability(self, skill_match, experience, aptitude_score, personality_score):
        """
        Predicts suitability probability.
        Returns: String (e.g., '75%')
        """
        if self.model is None:
            if not self.load_model():
                return "Model Not Trained"

        # Prepare input
        input_data = pd.DataFrame([[skill_match, experience, aptitude_score, personality_score]], 
                                 columns=['skill_match', 'experience_years', 'aptitude_score', 'personality_score'])
        
        # Get probability for class 1 (Selected)
        probs = self.model.predict_proba(input_data)
        suitability_prob = probs[0][1] * 100
        
        return f"{int(suitability_prob)}%"

if __name__ == "__main__":
    trainer = SuitabilityModel()
    if trainer.train():
        # Test prediction
        print("\n--- Testing Prediction ---")
        # Example: 80% skill match, 5 years exp, 85 assessment, 90 education
        res = trainer.predict_suitability(80, 5, 85, 90)
        print(f"Suitability Score Preduction: {res}")
