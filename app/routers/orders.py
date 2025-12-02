from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from sqlalchemy.orm import selectinload

from app.db.database import engine
from app.auth import get_current_user
from app.models import CartItem, Product, Order, OrderItem
from app.schemas import OrderOut, OrderItemOut

router = APIRouter()


@router.post("/", response_model=OrderOut)
def create_order(user=Depends(get_current_user)):
    with Session(engine) as session:
        # Получаем элементы корзины пользователя
        cart_statement = select(CartItem).where(CartItem.user_id == user.id)
        cart_items = session.exec(cart_statement).all()
        
        if not cart_items:
            raise HTTPException(status_code=400, detail="Cart is empty")
        
        # Проверяем наличие товаров на складе и считаем общую сумму
        total = 0.0
        for ci in cart_items:
            prod = session.get(Product, ci.product_id)
            if not prod:
                raise HTTPException(status_code=404, detail=f"Product {ci.product_id} not found")
            if prod.stock < ci.quantity:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Insufficient stock for product {prod.name} (id: {prod.id})"
                )
            total += prod.price * ci.quantity
        
        order = Order(user_id=user.id, total=total, status="created")
        session.add(order)
        session.flush()  
        
        for ci in cart_items:
            prod = session.get(Product, ci.product_id)
            oi = OrderItem(
                order_id=order.id, 
                product_id=prod.id, 
                quantity=ci.quantity, 
                price=prod.price
            )
            session.add(oi)
            prod.stock -= ci.quantity
            session.add(prod)
            session.delete(ci)
        
        session.commit()
        
        statement = select(Order).where(Order.id == order.id).options(
            selectinload(Order.items)
        )
        order_with_items = session.exec(statement).first()
        
        return order_with_items


@router.get("/", response_model=List[OrderOut])
def list_orders(user=Depends(get_current_user)):
    with Session(engine) as session:
        statement = select(Order).where(Order.user_id == user.id).options(
            selectinload(Order.items)
        ).order_by(Order.created_at.desc())
        
        orders = session.exec(statement).all()
        return orders


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user=Depends(get_current_user)):
    with Session(engine) as session:
        statement = select(Order).where(
            Order.id == order_id, 
            Order.user_id == user.id
        ).options(
            selectinload(Order.items)
        )
        
        order = session.exec(statement).first()
        
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        
        return order