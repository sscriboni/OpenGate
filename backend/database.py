# EdgeAI OpenGate Backend Demo - v1.0.0 (Novembre 2025)
# Database SQLite e modelli ORM SQLAlchemy

from sqlalchemy import create_engine, Column, Integer, String, Time, DateTime, Boolean
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import datetime, time

DATABASE_URL = "sqlite:///./opengate.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Plate(Base):
    __tablename__ = "plates"
    id = Column(Integer, primary_key=True, index=True)
    plate_number = Column(String, unique=True, index=True)
    start_time = Column(Time, default=time(0, 0))
    end_time = Column(Time, default=time(23, 59))

class AccessLog(Base):
    __tablename__ = "access_log"
    id = Column(Integer, primary_key=True, index=True)
    plate_number = Column(String)
    timestamp = Column(DateTime, default=datetime.utcnow)
    authorized = Column(Boolean)

def init_db():
    Base.metadata.create_all(bind=engine)
