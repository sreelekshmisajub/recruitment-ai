import json
from django.shortcuts import render, get_object_or_404, redirect
from django.views.generic import ListView, DetailView, TemplateView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseForbidden
from django.utils import timezone
from django.db.models import Avg, Count, Q
from .models import Assessment, Question, CandidateAssessmentAccess, AssessmentAttempt, CandidateResponse
from apps.jobs.models import Application, Job
from django.contrib.auth import get_user_model

User = get_user_model()

class RecruiterOnlyMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated or request.user.role != 'recruiter':
            return HttpResponseForbidden("Only recruiters can access this page.")
        return super().dispatch(request, *args, **kwargs)

class CandidateOnlyMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated or request.user.role != 'candidate':
            return HttpResponseForbidden("Only candidates can access this page.")
        return super().dispatch(request, *args, **kwargs)

# Recruiter Views
class RecruiterAssessmentDashboardView(RecruiterOnlyMixin, TemplateView):
    template_name = 'recruiter/assessments_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        assessments = Assessment.objects.filter(created_by=user)
        
        # Stats
        total_assessments = assessments.count()
        attempts = AssessmentAttempt.objects.filter(assessment__created_by=user)
        candidates_tested = attempts.values('candidate').distinct().count()
        avg_score = attempts.aggregate(Avg('score_percent'))['score_percent__avg'] or 0
        
        pass_rate = 0
        if attempts.count() > 0:
            pass_count = sum(1 for a in attempts if a.score_percent >= a.assessment.pass_cutoff_percent)
            pass_rate = (pass_count / attempts.count()) * 100

        context.update({
            'total_assessments': total_assessments,
            'candidates_tested': candidates_tested,
            'avg_score': round(avg_score, 1),
            'pass_rate': round(pass_rate, 1),
            'assessments': assessments.order_by('-created_at'),
            'recent_results': AssessmentAttempt.objects.filter(assessment__created_by=user, is_completed=True).order_by('-submitted_at')[:10],
            'jobs': Job.objects.filter(recruiter=user, is_active=True),
        })
        return context

class AssessmentCreateAJAXView(RecruiterOnlyMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            data = json.loads(request.body)
            job_id = data.get('job_id')
            title = data.get('title')
            category = data.get('category')
            duration = data.get('duration_minutes', 30)
            cutoff = data.get('pass_cutoff_percent', 50)
            questions_data = data.get('questions', [])

            job = Job.objects.get(id=job_id, recruiter=request.user)
            assessment = Assessment.objects.create(
                title=title,
                category=category,
                job=job,
                duration_minutes=duration,
                pass_cutoff_percent=cutoff,
                created_by=request.user,
                status='live' # Default to live if questions exist
            )

            for q in questions_data:
                Question.objects.create(
                    assessment=assessment,
                    text=q['text'],
                    option_a=q['option_a'],
                    option_b=q['option_b'],
                    option_c=q['option_c'],
                    option_d=q['option_d'],
                    correct_option=q['correct_option']
                )

            return JsonResponse({'status': 'success', 'assessment_id': assessment.id})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

# Candidate Views
class CandidateAssessmentDashboardView(CandidateOnlyMixin, TemplateView):
    template_name = 'candidate/assessments_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Show all assessments available for jobs they applied to, but mark lock/unlock
        user = self.request.user
        applications = Application.objects.filter(candidate=user)
        job_ids = applications.values_list('job_id', flat=True)
        
        assessments = Assessment.objects.filter(job_id__in=job_ids, status='live')
        access_map = {a.assessment_id: a.is_unlocked for a in CandidateAssessmentAccess.objects.filter(candidate=user)}
        
        assessment_data = []
        for a in assessments:
            unlocked = access_map.get(a.id, False)
            attempt = AssessmentAttempt.objects.filter(candidate=user, assessment=a, is_completed=True).first()
            assessment_data.append({
                'assessment': a,
                'is_unlocked': unlocked,
                'is_completed': attempt is not None,
                'is_passed': attempt.is_passed if attempt else False,
                'score': attempt.score_percent if attempt else None
            })

        context['assessments'] = assessment_data
        return context

class AssessmentExamView(CandidateOnlyMixin, DetailView):
    model = Assessment
    template_name = 'candidate/assessment_exam.html'
    context_object_name = 'assessment'

    def get(self, request, *args, **kwargs):
        assessment = self.get_object()
        # Check access
        access = CandidateAssessmentAccess.objects.filter(candidate=request.user, assessment=assessment).first()
        if not access or not access.is_unlocked:
            return HttpResponseForbidden("You are not shortlisted for this assessment.")
        
        # Check if already completed
        if AssessmentAttempt.objects.filter(candidate=request.user, assessment=assessment, is_completed=True).exists():
            return redirect('candidate-assessments')

        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['questions'] = self.object.questions.all()
        # Create or Get attempt
        attempt, created = AssessmentAttempt.objects.get_or_create(
            candidate=self.request.user,
            assessment=self.object,
            is_completed=False,
            defaults={'started_at': timezone.now(), 'score_percent': 0.0, 'is_anomaly': False}
        )
        context['attempt'] = attempt
        return context

class AssessmentSubmitAJAXView(CandidateOnlyMixin, View):
    def post(self, request, pk, *args, **kwargs):
        try:
            assessment = Assessment.objects.get(pk=pk)
            attempt = AssessmentAttempt.objects.get(candidate=request.user, assessment=assessment, is_completed=False)
            data = json.loads(request.body)
            responses = data.get('responses', []) # List of {question_id: id, option: 'A'}

            correct_count = 0
            total_questions = assessment.questions.count()

            for res in responses:
                question = Question.objects.get(id=res['question_id'], assessment=assessment)
                is_correct = (question.correct_option == res['option'])
                if is_correct:
                    correct_count += 1
                
                CandidateResponse.objects.create(
                    attempt=attempt,
                    candidate=request.user,
                    question=question,
                    selected_option=res['option'],
                    is_correct=is_correct
                )

            score_percent = (correct_count / total_questions * 100) if total_questions > 0 else 0
            attempt.score_percent = score_percent
            attempt.submitted_at = timezone.now()
            attempt.is_completed = True
            
            # Anomaly Detection: finishes in < 20% of duration
            duration_used = (attempt.submitted_at - attempt.started_at).total_seconds() / 60
            if duration_used < (assessment.duration_minutes * 0.2):
                attempt.is_anomaly = True
                
            attempt.save()

            return JsonResponse({'status': 'success', 'score': score_percent, 'is_anomaly': attempt.is_anomaly})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

class AIQuestionGenerateView(RecruiterOnlyMixin, View):
    def post(self, request, *args, **kwargs):
        # Placeholder for Claude API integration
        # For now, return mock questions
        data = json.loads(request.body)
        topic = data.get('topic', 'General')
        difficulty = data.get('difficulty', 'Medium')
        
        # Mocking AI response
        mock_questions = [
            {
                'text': f"Sample AI Generated Question about {topic} 1?",
                'option_a': 'Option 1', 'option_b': 'Option 2', 'option_c': 'Option 3', 'option_d': 'Option 4',
                'correct_option': 'A'
            },
            {
                'text': f"Sample AI Generated Question about {topic} 2?",
                'option_a': 'Option 1', 'option_b': 'Option 2', 'option_c': 'Option 3', 'option_d': 'Option 4',
                'correct_option': 'B'
            }
        ]
        return JsonResponse({'questions': mock_questions})
