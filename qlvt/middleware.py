from django.utils.deprecation import MiddlewareMixin
from django.contrib.auth.models import Group
from .routers import set_active_branch
from .models import UserProfile


class ActiveBranchMiddleware(MiddlewareMixin):
    """
    Determine the active branch (CN1/CN2) per request and set it for DB routing.
    Priority:
    1) Header X-Branch: 'CN1' | 'CN2' (useful for admin/testing and CongTy role)
    2) Session key 'active_branch'
    3) Default 'CN1'

    Note:
    - In a full implementation, for users in ChiNhanh/User groups you should fix the branch
      to the user's assigned branch and ignore arbitrary header changes.
    - For CongTy group, allow switching via header or UI selection.
    """

    def process_request(self, request):
        # Default branch source from header/session
        branch = request.META.get('HTTP_X_BRANCH') or request.session.get('active_branch')
        if branch not in {'CN1', 'CN2'}:
            branch = 'CN1'

        # Enforce by group: CongTy can switch; ChiNhanh/User locked to profile branch
        user = getattr(request, 'user', None)
        if getattr(user, 'is_authenticated', False):
            # CongTy or Admin (or superuser) can switch
            if getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)):
                # allow header/session choice
                pass
            elif getattr(user, 'groups', None) and user.groups.filter(name__in=['ChiNhanh', 'User']).exists():
                try:
                    profile = UserProfile.objects.select_related('MACN').get(user=user)
                    if profile.MACN and profile.MACN.MACN in {'CN1', 'CN2'}:
                        branch = profile.MACN.MACN
                except UserProfile.DoesNotExist:
                    # No profile set; keep current branch (defaults to CN1)
                    pass

        set_active_branch(branch)
        # Attach to request for downstream views
        request.active_branch = branch

    def process_response(self, request, response):
        # For debugging, expose branch used
        try:
            response['X-Active-Branch'] = getattr(request, 'active_branch', '')
        except Exception:
            pass
        return response
