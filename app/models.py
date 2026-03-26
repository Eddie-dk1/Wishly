"""
Модели базы данных для Wishly
"""
from datetime import datetime
from enum import Enum
from sqlalchemy import Column, Integer, BigInteger, String, Text, Boolean, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class WishItemStatus(str, Enum):
    """Статус подарка"""
    FREE = "free"
    RESERVED = "reserved"


class User(Base):
    """Пользователь"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Связи
    wishlists = relationship("Wishlist", back_populates="owner", cascade="all, delete-orphan")
    accesses = relationship("Access", back_populates="user", cascade="all, delete-orphan")


class Wishlist(Base):
    """Вишлист"""
    __tablename__ = "wishlists"
    
    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    is_private = Column(Boolean, default=False, nullable=False)
    share_token = Column(String(64), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Связи
    owner = relationship("User", back_populates="wishlists")
    items = relationship("WishItem", back_populates="wishlist", cascade="all, delete-orphan")
    accesses = relationship("Access", back_populates="wishlist", cascade="all, delete-orphan")


class WishItem(Base):
    """Подарок в вишлисте"""
    __tablename__ = "wish_items"
    
    id = Column(Integer, primary_key=True)
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    link = Column(String(512), nullable=True)
    status = Column(SQLEnum(WishItemStatus), default=WishItemStatus.FREE, nullable=False)
    reserved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Связи
    wishlist = relationship("Wishlist", back_populates="items")
    reserver = relationship("User", foreign_keys=[reserved_by])


class Access(Base):
    """Доступ пользователя к вишлисту (добавленные по ссылке)"""
    __tablename__ = "access"
    
    wishlist_id = Column(Integer, ForeignKey("wishlists.id", ondelete="CASCADE"), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Связи
    wishlist = relationship("Wishlist", back_populates="accesses")
    user = relationship("User", back_populates="accesses")

