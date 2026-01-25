import os
from datetime import datetime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy import create_engine, BigInteger, String, JSON, Integer, DateTime, select, delete, func

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=True)
    address: Mapped[dict] = mapped_column(JSON, nullable=True)
    bonus_used: Mapped[int] = mapped_column(Integer, default=0) # 0 for False, 1 for True

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(20), unique=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    user_name: Mapped[str] = mapped_column(String(255))
    items: Mapped[dict] = mapped_column(JSON)
    total: Mapped[int] = mapped_column(Integer)
    payment_method: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

DATABASE_URL = os.environ.get("DATABASE_URL", "")
engine = create_engine(DATABASE_URL)

def init_db():
    Base.metadata.create_all(engine)

def save_user(user_id, name=None, address=None):
    with Session(engine) as session:
        user = session.get(User, user_id)
        if not user:
            user = User(user_id=user_id)
            session.add(user)
        if name:
            user.name = name
        if address:
            user.address = address
        session.commit()

def get_user(user_id):
    with Session(engine) as session:
        return session.get(User, user_id)

def get_all_users():
    with Session(engine) as session:
        return session.query(User).all()

def save_order(order_data):
    with Session(engine) as session:
        order = Order(
            order_id=order_data['order_id'],
            user_id=order_data['user_id'],
            user_name=order_data['user_display_name'],
            items=order_data['items'],
            total=order_data['total'],
            payment_method=order_data['payment_method']
        )
        session.add(order)
        
        # Mark bonus as used
        user = session.get(User, order_data['user_id'])
        if user:
            user.bonus_used = 1
            
        session.commit()

def delete_order(order_id):
    with Session(engine) as session:
        stmt = delete(Order).where(Order.order_id == order_id)
        session.execute(stmt)
        session.commit()

def get_stats(start_date):
    with Session(engine) as session:
        orders = session.execute(
            select(Order).where(Order.created_at >= start_date)
        ).scalars().all()
        return orders
