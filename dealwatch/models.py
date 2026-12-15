from typing import Annotated

from pydantic import BaseModel, Field, HttpUrl, StringConstraints

Key = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True,
                                      pattern=r"^[a-z0-9_-]{1,80}$")]
Price = Annotated[int, Field(strict=True, gt=0, le=10**12)]


class Listing(BaseModel):
    platform: Key
    sku: Key
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


class Submission(Listing):
    title: str = Field(min_length=1, max_length=160, pattern=r"\S")
    url: HttpUrl
    price_paise: Price


class Watch(Listing):
    target_paise: Price
