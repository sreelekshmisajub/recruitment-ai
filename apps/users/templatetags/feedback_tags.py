from django import template

register = template.Library()

@register.filter
def feedbacks_by_role(feedbacks, role):
    if not feedbacks:
        return []
    return [fb for fb in feedbacks if getattr(fb.user, 'role', None) == role]
