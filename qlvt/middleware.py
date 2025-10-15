from django.utils.deprecation import MiddlewareMixin
from django.contrib.auth.models import Group
from .routers import set_active_branch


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
        branch = request.META.get('HTTP_X_BRANCH')  # Headers like X-Branch become HTTP_X_BRANCH
        if not branch:
            branch = request.session.get('active_branch')
        if branch not in {'CN1', 'CN2'}:
            # TODO: infer from authenticated user when mapping User->NhanVien is available
            branch = 'CN1'

        # Optional: enforce by group
        user = getattr(request, 'user', None)
        if user and user.is_authenticated:
            # Example policy: CongTy can switch, others currently accept provided/default branch
            if Group.objects.filter(user=user, name='CongTy').exists():
                pass  # allow header/session choice
            # elif Group.objects.filter(user=user, name__in=['ChiNhanh', 'User']).exists():
            #     branch = get_user_branch(user)  # implement later when mapping exists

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
