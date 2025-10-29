from django.utils.deprecation import MiddlewareMixin
from django.contrib.auth.models import Group
from .routers import set_active_branch
from .models import UserProfile
import logging

logger = logging.getLogger(__name__)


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
            try:
                group_names = list(getattr(user, 'groups', None).values_list('name', flat=True)) if getattr(user, 'groups', None) else []
            except Exception:
                group_names = []
            # CongTy or Admin (or superuser) can switch
            if getattr(user, 'groups', None) and (user.groups.filter(name__in=['CongTy', 'Admin']).exists() or getattr(user, 'is_superuser', False)):
                # allow header/session choice
                pass
            elif getattr(user, 'groups', None) and user.groups.filter(name__in=['ChiNhanh', 'User']).exists():
                try:
                    print(f"[ActiveBranchMiddleware] Start resolve: user={getattr(user,'username',None)} groups={group_names} current_branch={branch}")
                    # Always read UserProfile from server3 where auth/reference data resides
                    profile = UserProfile.objects.using('server3').select_related('MACN').get(user=user)
                    raw_macn = getattr(getattr(profile, 'MACN', None), 'MACN', None)
                    print(f"[ActiveBranchMiddleware] Profile MACN raw={raw_macn}")
                    if profile.MACN:
                        code = str(raw_macn or '').strip().upper()
                        print(f"[ActiveBranchMiddleware] Profile MACN normalized={code}")
                        if code in {'CN1', 'CN2'}:
                            branch = code
                            try:
                                # Persist to session so subsequent requests also use this branch
                                request.session['active_branch'] = branch
                            except Exception as sess_e:
                                print(f"[ActiveBranchMiddleware] Failed to persist session active_branch: {sess_e}")
                    logger.info("ActiveBranchMiddleware: user=%s groups=%s profile_macn=%s normalized=%s final_branch=%s", getattr(user, 'username', None), group_names, raw_macn, locals().get('code', None), branch)
                    print(f"[ActiveBranchMiddleware] Final branch={branch}")
                except UserProfile.DoesNotExist:
                    # No profile set; keep current branch (defaults to CN1)
                    logger.info("ActiveBranchMiddleware: user=%s groups=%s no_profile final_branch=%s", getattr(user, 'username', None), group_names, branch)
                    print(f"[ActiveBranchMiddleware] No UserProfile for user={getattr(user,'username',None)}, keep branch={branch}")
                except Exception as e:
                    # Catch-all to surface unexpected issues in logs
                    logger.exception("ActiveBranchMiddleware: unexpected error while resolving branch for user=%s", getattr(user, 'username', None))
                    print(f"[ActiveBranchMiddleware] Exception while resolving branch: {e}")
        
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
