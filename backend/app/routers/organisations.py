from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import MembershipOut

router = APIRouter(prefix="/api/organisations", tags=["organisations"])


@router.get("", response_model=list[MembershipOut])
def list_my_organisations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Returns every organisation the current user belongs to, with their role
    in each. The frontend uses this to populate the organisation switcher.
    """
    return user.memberships
