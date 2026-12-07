from typing import Annotated

from pydantic import AfterValidator, EmailStr

# Email that is validated AND lowercased, so "Uzair@X.com" and "uzair@x.com" are the same user
NormalizedEmail = Annotated[EmailStr, AfterValidator(lambda v: v.lower())]
