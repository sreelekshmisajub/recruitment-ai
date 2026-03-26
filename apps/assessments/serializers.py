from rest_framework import serializers
from .models import Assessment, Question, CandidateAssessmentAccess, AssessmentAttempt, CandidateResponse

class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = '__all__'

class AssessmentSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)
    created_by_name = serializers.ReadOnlyField(source='created_by.username')
    job_title = serializers.ReadOnlyField(source='job.title')

    class Meta:
        model = Assessment
        fields = '__all__'

class CandidateAssessmentAccessSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateAssessmentAccess
        fields = '__all__'

class AssessmentAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssessmentAttempt
        fields = '__all__'

class CandidateResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateResponse
        fields = '__all__'
