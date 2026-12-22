from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal


class JobURLRequest(BaseModel):
    url: str
    # Optional raw Cookie header string for authenticated fetches
    cookie: Optional[str] = None


class JobDescription(BaseModel):
    title: str
    company: str
    description: str
    requirements: list[str]
    url: str
    source: Optional[str] = None


class CoverLetterRequest(BaseModel):
    job_description: JobDescription
    user_name: Optional[str] = "Applicant"
    user_skills: Optional[str] = ""
    context_text: Optional[str] = None
    custom_instructions: Optional[str] = None
    language: Optional[str] = "english"  # "english" | "german"


class JobMatchRequest(BaseModel):
    job_description: str = Field(min_length=1, max_length=50_000)
    context_text: str = Field(min_length=1, max_length=200_000)


class RewriteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    action: Literal["shorter", "more_formal", "paragraph"]
    paragraph_index: Optional[int] = None
    language: str = "english"
    company: str = Field(default="", max_length=300)


class CoverLetterResponse(BaseModel):
    cover_letter: str
    job_title: str
    company: str
    first_name: Optional[str] = ""
    surname: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    linkedin: Optional[str] = ""
    website: Optional[str] = ""
    address: Optional[str] = ""
    address_street: Optional[str] = ""
    address_postcode: Optional[str] = ""
    address_city: Optional[str] = ""
    address_country: Optional[str] = ""
    user_name_detected: Optional[str] = ""
    source: Optional[str] = "local"
    alternative_id: Optional[str] = ""


class GeneratedLetterData(BaseModel):
    """Individual generated letter from race mode."""

    model: str
    letter: str
    timestamp: str


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: Optional[str] = None


class UpdateApplicationStatusRequest(BaseModel):
    status: str


class UpdateApplicationRequest(BaseModel):
    """Request model for updating an existing application."""

    job_title: Optional[str] = None
    company: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None
    header: Optional[Dict[str, Any]] = None
    cover_letter_body: Optional[str] = None


class CreateApplicationRequest(BaseModel):
    """Request model for manually creating a new application."""

    job_title: str
    company: str
    job_url: Optional[str] = ""
    status: str = "applied"
    notes: Optional[str] = ""
    cover_letter_body: Optional[str] = ""


class SaveApplicationRequest(BaseModel):
    """Request model for saving complete application workflow."""

    # Job Description data
    job_url: str
    job_title: str
    job_company: str
    job_description: str
    job_requirements: List[str]
    job_source: str = "LinkedIn"

    # Generated letters (all versions from race mode)
    generated_letters: List[GeneratedLetterData]

    # Final application data
    selected_letter_index: int = 0
    header: Dict[str, Any]  # Contains name, email, phone, address fields, etc.
    cover_letter_body: str  # Final edited cover letter text


class SaveApplicationResponse(BaseModel):
    """Response model after saving application."""

    success: bool
    application_id: int
    job_description_id: int
    generated_letter_id: int
    message: str = "Application saved successfully"
