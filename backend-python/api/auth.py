from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timedelta
import jwt
import bcrypt

router = APIRouter(prefix="/auth", tags=["auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

SECRET_KEY = "change-me-in-production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


class UserRegister(BaseModel):
    username: str
    email: str
    password: str


class UserLogin(BaseModel):
    username: str
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: Optional[str] = None


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme)) -> TokenData:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        return TokenData(username=username)
    except jwt.PyJWTError:
        raise credentials_exception


# Sample URL: POST http://127.0.0.1:8000/auth/register
# Body: {"username":"demo","email":"demo@example.com","password":"secret"}
@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(user: UserRegister):
    hashed_password = bcrypt.hashpw(user.password.encode(), bcrypt.gensalt()).decode()
    # TODO: persist user to database
    return {"message": "User registered successfully", "username": user.username}


# Sample URL: POST http://127.0.0.1:8000/auth/login
# Form data: username=demo, password=secret
@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    # TODO: validate against database
    # Placeholder: reject unless credentials are verified
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid username or password",
        headers={"WWW-Authenticate": "Bearer"},
    )


# Sample URL: POST http://127.0.0.1:8000/auth/logout
# Header: Authorization: Bearer <token>
@router.post("/logout")
async def logout(current_user: TokenData = Depends(get_current_user)):
    # JWT is stateless; client should discard the token.
    # TODO: add token to a server-side blocklist if needed.
    return {"message": "Logged out successfully"}


# Sample URL: GET http://127.0.0.1:8000/auth/me
# Header: Authorization: Bearer <token>
@router.get("/me")
async def get_me(current_user: TokenData = Depends(get_current_user)):
    return {"username": current_user.username}


# Sample URL: POST http://127.0.0.1:8000/auth/refresh
# Header: Authorization: Bearer <token>
@router.post("/refresh", response_model=Token)
async def refresh_token(current_user: TokenData = Depends(get_current_user)):
    access_token = create_access_token(data={"sub": current_user.username})
    return {"access_token": access_token, "token_type": "bearer"}
