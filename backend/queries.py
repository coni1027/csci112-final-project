"""Backend query functions for the FMCG Product Distribution System.

The aggregation pipelines follow Milestone 2 access patterns. Fixes needed to
make the submitted examples executable against the group's seed schema are noted
in BACKEND_README.md. No Streamlit/UI code is included.
"""
from datetime import datetime, timedelta
from .database import db, client


def _list(collection, pipeline):
    return list(db[collection].aggregate(pipeline))


# 1. View all available products
# Original intent: sum available inventory across warehouses and show products
# with stock. The source pipeline started from products but referenced inventory.
def view_available_products():
    pipeline = [
        {"$addFields": {"quantityAvailable": {"$subtract": ["$quantityTotal", "$quantityAllocatedForOrders"]}}},
        {"$group": {"_id": "$productId", "quantityAvailable": {"$sum": "$quantityAvailable"}}},
        {"$match": {"quantityAvailable": {"$gt": 0}}},
        {"$lookup": {"from": "products", "localField": "_id", "foreignField": "_id", "as": "productInfo"}},
        {"$unwind": "$productInfo"},
        {"$project": {"_id": 0, "productId": "$_id", "brand": "$productInfo.brand", "name": "$productInfo.name", "category": "$productInfo.category", "quantityAvailable": 1}}
    ]
    return _list("warehouseInventory", pipeline)


# 2. Check order availability at the seller's assigned warehouse
def check_order_availability(seller_id):
    pipeline = [
        {"$match": {"sellerId": seller_id}},
        {"$unwind": "$items"},
        {"$lookup": {"from": "sellers", "localField": "sellerId", "foreignField": "_id", "as": "sellerDetails"}},
        {"$unwind": "$sellerDetails"},
        {"$lookup": {"from": "warehouses", "localField": "sellerDetails.assignedWarehouseId", "foreignField": "_id", "as": "warehouseDetails"}},
        {"$unwind": "$warehouseDetails"},
        {"$lookup": {"from": "products", "localField": "items.productId", "foreignField": "_id", "as": "productDetails"}},
        {"$unwind": "$productDetails"},
        {"$lookup": {"from": "warehouseInventory", "let": {"warehouseId": "$warehouseDetails._id", "productId": "$items.productId"}, "pipeline": [{"$match": {"$expr": {"$and": [{"$eq": ["$warehouseId", "$$warehouseId"]}, {"$eq": ["$productId", "$$productId"]}]}}}], "as": "inventoryDetails"}},
        {"$unwind": {"path": "$inventoryDetails", "preserveNullAndEmptyArrays": True}},
        {"$project": {"_id": 0, "orderId": "$_id", "productId": "$items.productId", "productName": "$productDetails.name", "requestedQty": "$items.requestedQty", "fulfilledAtAssignedWarehouse": {"$gte": [{"$subtract": [{"$ifNull": ["$inventoryDetails.quantityTotal", 0]}, {"$ifNull": ["$inventoryDetails.quantityAllocatedForOrders", 0]}]}, "$items.requestedQty"]}}}
    ]
    return _list("orders", pipeline)


# 3. View seller orders and status
def view_seller_orders(seller_id):
    pipeline = [
        {"$match": {"sellerId": seller_id}}, {"$unwind": "$items"},
        {"$lookup": {"from": "products", "localField": "items.productId", "foreignField": "_id", "as": "productDetails"}},
        {"$unwind": "$productDetails"},
        {"$group": {"_id": "$_id", "orderDate": {"$first": "$orderDate"}, "orderStatus": {"$first": "$status"}, "fulfillmentStatus": {"$first": "$fulfillmentStatus"}, "products": {"$push": {"productId": "$items.productId", "productName": "$productDetails.name", "requestedQty": "$items.requestedQty"}}}},
        {"$project": {"_id": 0, "orderId": "$_id", "orderDate": 1, "orderStatus": 1, "fulfillmentStatus": 1, "products": 1}},
        {"$sort": {"orderDate": -1}}
    ]
    return _list("orders", pipeline)


# 4. Retrieve seller sales history
def seller_sales_history(seller_id):
    pipeline = [
        {"$match": {"sellerId": seller_id}}, {"$unwind": "$items"},
        {"$lookup": {"from": "products", "localField": "items.productId", "foreignField": "_id", "as": "productDetails"}},
        {"$unwind": "$productDetails"},
        {"$project": {"_id": 0, "submittedAt": 1, "productId": "$items.productId", "productName": "$productDetails.name", "unitsSold": "$items.unitsSold", "remainingStock": "$items.remainingStock", "supplyStatus": "$items.supplyStatus"}},
        {"$sort": {"submittedAt": -1}}
    ]
    return _list("salesReports", pipeline)


# 5. Identify oversupplied/undersupplied sellers (30-day window; 50% / 10%)
def identify_supply_status(seller_id, since_date=None):
    if since_date is None:
        since_date = datetime.now() - timedelta(days=30)
    oversupply_threshold = 0.5
    undersupply_threshold = 0.1
    pipeline = [
        {"$match": {"sellerId": seller_id, "submittedAt": {"$gte": since_date}}},
        {"$sort": {"submittedAt": -1}}, {"$unwind": "$items"},
        {"$group": {"_id": "$items.productId", "unitsSold": {"$sum": "$items.unitsSold"}, "remainingStock": {"$first": "$items.remainingStock"}}},
        {"$lookup": {"from": "products", "localField": "_id", "foreignField": "_id", "as": "productDetails"}}, {"$unwind": "$productDetails"},
        {"$lookup": {"from": "deliveries", "let": {"productId": "$_id"}, "pipeline": [
            {"$match": {"sellerId": seller_id, "status": {"$in": ["received", "adjusted"]}, "receivedAt": {"$gte": since_date}}},
            {"$unwind": "$items"}, {"$match": {"$expr": {"$eq": ["$items.productId", "$$productId"]}}},
            {"$group": {"_id": None, "totalReceived": {"$sum": "$items.receivedQty"}}}
        ], "as": "deliveryHistory"}},
        {"$addFields": {"totalReceived": {"$ifNull": [{"$arrayElemAt": ["$deliveryHistory.totalReceived", 0]}, 0]}}},
        {"$project": {"_id": 0, "sellerId": seller_id, "productId": "$_id", "productName": "$productDetails.name", "unitsSold": 1, "remainingStock": 1, "previousDeliveredQuantity": "$totalReceived", "supplyStatus": {"$switch": {"branches": [
            {"case": {"$eq": ["$totalReceived", 0]}, "then": "No Deliveries"},
            {"case": {"$gte": ["$remainingStock", {"$multiply": ["$totalReceived", oversupply_threshold]}]}, "then": "Oversupplied"},
            {"case": {"$lte": ["$remainingStock", {"$multiply": ["$totalReceived", undersupply_threshold]}]}, "then": "Undersupplied"}
        ], "default": "Balanced"}}}}
    ]
    return _list("salesReports", pipeline)


# 6. Approved orders awaiting fulfillment for a warehouse
def approved_orders_awaiting_warehouse(warehouse_id):
    pipeline = [
        {"$match": {"status": "approved", "fulfillmentStatus": {"$ne": "fulfilled"}}},
        {"$unwind": "$warehouseAllocations"},
        {"$match": {"warehouseAllocations.warehouseId": warehouse_id, "warehouseAllocations.status": {"$ne": "delivered"}}},
        {"$project": {"_id": 0, "orderId": "$_id", "sellerId": 1, "orderDate": 1, "fulfillmentStatus": 1, "allocation": "$warehouseAllocations"}}
    ]
    return _list("orders", pipeline)


# 7. Product inventory across warehouses
def product_inventory_across_warehouses(product_id):
    pipeline = [
        {"$match": {"productId": product_id}},
        {"$addFields": {"quantityAvailable": {"$subtract": ["$quantityTotal", "$quantityAllocatedForOrders"]}}},
        {"$lookup": {"from": "warehouses", "localField": "warehouseId", "foreignField": "_id", "as": "warehouseDetails"}}, {"$unwind": "$warehouseDetails"},
        {"$lookup": {"from": "products", "localField": "productId", "foreignField": "_id", "as": "productDetails"}}, {"$unwind": "$productDetails"},
        {"$project": {"_id": 0, "productId": "$productId", "productName": "$productDetails.name", "warehouseId": "$warehouseId", "warehouseName": "$warehouseDetails.name", "totalStock": "$quantityTotal", "allocatedStock": "$quantityAllocatedForOrders", "availableStock": "$quantityAvailable"}},
        {"$sort": {"availableStock": -1}},
        {"$group": {"_id": "$productId", "productName": {"$first": "$productName"}, "totalStock": {"$sum": "$totalStock"}, "totalAllocatedStock": {"$sum": "$allocatedStock"}, "totalAvailableStock": {"$sum": "$availableStock"}, "warehouses": {"$push": {"warehouseId": "$warehouseId", "warehouseName": "$warehouseName", "totalStock": "$totalStock", "allocatedStock": "$allocatedStock", "availableStock": "$availableStock"}}}},
        {"$project": {"_id": 0, "productId": "$_id", "productName": 1, "totalStock": 1, "totalAllocatedStock": 1, "totalAvailableStock": 1, "warehouses": 1}}
    ]
    return _list("warehouseInventory", pipeline)


# 8. Alternative warehouses with available stock
def alternative_warehouses(product_id, assigned_warehouse_id):
    pipeline = [
        {"$match": {"productId": product_id, "warehouseId": {"$ne": assigned_warehouse_id}}},
        {"$addFields": {"availableStock": {"$subtract": ["$quantityTotal", "$quantityAllocatedForOrders"]}}},
        {"$match": {"availableStock": {"$gt": 0}}}, {"$sort": {"availableStock": -1}},
        {"$lookup": {"from": "warehouses", "localField": "warehouseId", "foreignField": "_id", "as": "warehouse"}}, {"$unwind": "$warehouse"},
        {"$project": {"_id": 0, "warehouseId": 1, "warehouseName": "$warehouse.name", "address": "$warehouse.address", "availableStock": 1}}
    ]
    return _list("warehouseInventory", pipeline)


# 9. Allocate stock and update inventory/order atomically (Atlas replica set required)
def allocate_stock(order_id, product_id, warehouse_id, quantity):
    if quantity <= 0:
        raise ValueError("quantity must be greater than zero")
    def operation(session):
        inventory_result = db.warehouseInventory.update_one(
            {"productId": product_id, "warehouseId": warehouse_id,
             "$expr": {"$gte": [{"$subtract": ["$quantityTotal", "$quantityAllocatedForOrders"]}, quantity]}},
            {"$inc": {"quantityAllocatedForOrders": quantity}, "$set": {"updatedAt": datetime.now()}}, session=session)
        if inventory_result.modified_count != 1:
            raise ValueError("Not enough available stock in this warehouse.")
        order_result = db.orders.update_one(
            {"_id": order_id, "status": "approved",
             "items": {"$elemMatch": {"productId": product_id, "unfulfilledQty": {"$gte": quantity}}}},
            {"$inc": {"items.$.allocatedQty": quantity, "items.$.unfulfilledQty": -quantity},
             "$push": {"warehouseAllocations": {"productId": product_id, "warehouseId": warehouse_id, "quantity": quantity, "status": "allocated"}}}, session=session)
        if order_result.modified_count != 1:
            raise ValueError("Order/product is not approved or does not have enough unfulfilled quantity.")
        return True
    with client.start_session() as session:
        return session.with_transaction(operation)


# 10. Track deliveries for an order and seller
def track_deliveries(order_id, seller_id):
    pipeline = [
        {"$match": {"orderId": order_id, "sellerId": seller_id}},
        {"$project": {"_id": 0, "deliveryId": "$_id", "status": 1, "scheduledDate": 1, "shippedAt": 1, "receivedAt": 1, "items": 1}},
        {"$sort": {"scheduledDate": 1}}
    ]
    return _list("deliveries", pipeline)


# 11. Low-stock products by warehouse (threshold is product.lowStockThreshold)
def identify_low_stock_products():
    pipeline = [
        {"$addFields": {"quantityAvailable": {"$subtract": ["$quantityTotal", "$quantityAllocatedForOrders"]}}},
        {"$lookup": {"from": "products", "localField": "productId", "foreignField": "_id", "as": "productInfo"}}, {"$unwind": "$productInfo"},
        {"$addFields": {"thresholdDifference": {"$subtract": ["$quantityAvailable", "$productInfo.lowStockThreshold"]}}},
        {"$match": {"thresholdDifference": {"$lte": 0}}},
        {"$lookup": {"from": "warehouses", "localField": "warehouseId", "foreignField": "_id", "as": "warehouseInfo"}}, {"$unwind": "$warehouseInfo"},
        {"$project": {"_id": 0, "productId": 1, "productName": "$productInfo.name", "warehouseId": 1, "warehouseName": "$warehouseInfo.name", "availableStock": "$quantityAvailable", "lowStockThreshold": "$productInfo.lowStockThreshold"}}
    ]
    return _list("warehouseInventory", pipeline)


# 12. Review pending restock request with sales/inventory/prior approvals
def review_restock_request(order_id):
    pipeline = [
        {"$match": {"_id": order_id, "status": "pending"}},
        {"$lookup": {"from": "sellers", "localField": "sellerId", "foreignField": "_id", "as": "sellerDetails"}}, {"$unwind": "$sellerDetails"},
        {"$unwind": "$items"},
        {"$lookup": {"from": "products", "localField": "items.productId", "foreignField": "_id", "as": "productDetails"}}, {"$unwind": "$productDetails"},
        {"$lookup": {"from": "salesReports", "let": {"sellerId": "$sellerId", "productId": "$items.productId"}, "pipeline": [
            {"$match": {"$expr": {"$eq": ["$sellerId", "$$sellerId"]}}}, {"$unwind": "$items"},
            {"$match": {"$expr": {"$eq": ["$items.productId", "$$productId"]}}}, {"$sort": {"submittedAt": -1}}, {"$limit": 1}
        ], "as": "salesDetails"}},
        {"$unwind": {"path": "$salesDetails", "preserveNullAndEmptyArrays": True}},
        {"$lookup": {"from": "warehouseInventory", "let": {"warehouseId": "$sellerDetails.assignedWarehouseId", "productId": "$items.productId"}, "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$warehouseId", "$$warehouseId"]}, {"$eq": ["$productId", "$$productId"]}]}}}
        ], "as": "inventoryDetails"}},
        {"$unwind": {"path": "$inventoryDetails", "preserveNullAndEmptyArrays": True}},
        {"$lookup": {"from": "orders", "let": {"sellerId": "$sellerId", "productId": "$items.productId", "currentOrderId": "$_id"}, "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$sellerId", "$$sellerId"]}, {"$ne": ["$_id", "$$currentOrderId"]}, {"$eq": ["$status", "approved"]}]}}},
            {"$unwind": "$items"}, {"$match": {"$expr": {"$eq": ["$items.productId", "$$productId"]}}}, {"$sort": {"orderDate": -1}},
            {"$project": {"_id": 0, "orderId": "$_id", "orderDate": 1, "requestedQty": "$items.requestedQty", "allocatedQty": "$items.allocatedQty", "unfulfilledQty": "$items.unfulfilledQty", "orderStatus": "$status"}}
        ], "as": "previousFulfillments"}},
        {"$project": {"_id": 0, "orderId": "$_id", "sellerId": 1, "sellerName": "$sellerDetails.name", "productId": "$items.productId", "productName": "$productDetails.name", "requestedQty": "$items.requestedQty", "unitsSold": {"$ifNull": ["$salesDetails.items.unitsSold", 0]}, "remainingStock": {"$ifNull": ["$salesDetails.items.remainingStock", 0]}, "supplyStatus": {"$ifNull": ["$salesDetails.items.supplyStatus", "No Report"]}, "availableWarehouseStock": {"$subtract": [{"$ifNull": ["$inventoryDetails.quantityTotal", 0]}, {"$ifNull": ["$inventoryDetails.quantityAllocatedForOrders", 0]}]}, "previousFulfillments": 1}}
    ]
    return _list("orders", pipeline)


# 13. Submit restock order (seller's assigned warehouse is fetched from DB)
def submit_restock_order(seller_id, items):
    seller = db.sellers.find_one({"_id": seller_id}, {"assignedWarehouseId": 1})
    if not seller:
        raise ValueError("Seller not found.")
    if not items:
        raise ValueError("At least one item is required.")
    order = {"sellerId": seller_id, "assignedWarehouseId": seller["assignedWarehouseId"], "orderDate": datetime.now(), "status": "pending", "fulfillmentStatus": "unfulfilled", "items": [], "warehouseAllocations": []}
    for item in items:
        order["items"].append({"productId": item["productId"], "requestedQty": int(item["requestedQty"]), "approvedQty": 0, "allocatedQty": 0, "unfulfilledQty": 0})
    result = db.orders.insert_one(order)
    return db.orders.find_one({"_id": result.inserted_id})


# 14. Submit sales report
def submit_sales_report(seller_id, sales_period, items):
    if not items:
        raise ValueError("At least one item is required.")
    report = {"sellerId": seller_id, "salesPeriod": sales_period, "submittedAt": datetime.now(), "items": []}
    for item in items:
        report["items"].append({"productId": item["productId"], "unitsSold": int(item["unitsSold"]), "remainingStock": int(item["remainingStock"]), **({"supplyStatus": item["supplyStatus"]} if item.get("supplyStatus") else {})})
    result = db.salesReports.insert_one(report)
    return db.salesReports.find_one({"_id": result.inserted_id})


# 15. Record delivery receipt/discrepancy and update order fulfillment status
# Delivery update is guarded by a transaction so the delivery and order stay consistent.
def record_delivery_receipt(delivery_id, product_id, received_qty, discrepancy_reason=None):
    if received_qty < 0:
        raise ValueError("received_qty cannot be negative")
    def operation(session):
        delivery = db.deliveries.find_one({"_id": delivery_id}, session=session)
        if not delivery:
            raise ValueError("Delivery not found.")
        expected = next((x.get("quantity", 0) for x in delivery.get("items", []) if x.get("productId") == product_id), None)
        if expected is None:
            raise ValueError("Product is not part of this delivery.")
        discrepancy = max(expected - received_qty, 0)
        set_values = {"status": "received" if discrepancy == 0 else "adjusted", "receivedAt": datetime.now(), "items.$[item].receivedQty": received_qty}
        if discrepancy:
            set_values["items.$[item].discrepancy"] = {"quantity": discrepancy, "reason": discrepancy_reason or "Quantity discrepancy recorded"}
        db.deliveries.update_one({"_id": delivery_id}, {"$set": set_values}, array_filters=[{"item.productId": product_id}], session=session)
        order_id = delivery["orderId"]
        # Mark allocation as delivered; the order fulfillment status is recomputed below.
        warehouse_id = next((x.get("warehouseId") for x in delivery.get("items", []) if x.get("productId") == product_id), None)
        db.orders.update_one(
            {"_id": order_id, "warehouseAllocations.productId": product_id, "warehouseAllocations.warehouseId": warehouse_id},
            {"$set": {"warehouseAllocations.$[allocation].status": "delivered"}},
            array_filters=[{"allocation.productId": product_id, "allocation.warehouseId": warehouse_id}], session=session)
        order = db.orders.find_one({"_id": order_id}, session=session)
        allocations = order.get("warehouseAllocations", [])
        has_unfulfilled = any(item.get("unfulfilledQty", 0) > 0 for item in order.get("items", []))
        all_delivered = len(allocations) > 0 and all(allocation.get("status") == "delivered" for allocation in allocations)
        if all_delivered and not has_unfulfilled:
            fulfillment_status = "fulfilled"
        elif any(allocation.get("status") == "delivered" for allocation in allocations):
            fulfillment_status = "partially fulfilled"
        else:
            fulfillment_status = "unfulfilled"
        db.orders.update_one({"_id": order_id}, {"$set": {"fulfillmentStatus": fulfillment_status}}, session=session)
        return {"deliveryId": delivery_id, "status": "received" if discrepancy == 0 else "adjusted", "discrepancy": discrepancy, "fulfillmentStatus": fulfillment_status}
    with client.start_session() as session:
        return session.with_transaction(operation)


# 16. Backorders and resolve one unfulfilled quantity with stock reservation
def list_unfulfilled_quantities():
    pipeline = [
        {"$match": {"items.unfulfilledQty": {"$gt": 0}}}, {"$unwind": "$items"},
        {"$match": {"items.unfulfilledQty": {"$gt": 0}}},
        {"$project": {"_id": 0, "orderId": "$_id", "sellerId": 1, "productId": "$items.productId", "unfulfilledQty": "$items.unfulfilledQty", "fulfillmentStatus": 1}}
    ]
    return _list("orders", pipeline)


def resolve_unfulfilled_quantity(order_id, product_id, warehouse_id, quantity):
    return allocate_stock(order_id, product_id, warehouse_id, quantity)


def cancel_unfulfilled_quantity(order_id, product_id, reason="Cancelled due to unavailable stock"):
    result = db.orders.update_one({"_id": order_id, "items.productId": product_id, "items.unfulfilledQty": {"$gt": 0}}, {"$set": {"items.$.unfulfilledQty": 0, "items.$.cancellationReason": reason}})
    return result.modified_count == 1


# 17. Warehouse stock summary
def warehouse_stock_summary():
    pipeline = [
        {"$lookup": {"from": "warehouses", "localField": "warehouseId", "foreignField": "_id", "as": "warehouseDetails"}}, {"$unwind": "$warehouseDetails"},
        {"$lookup": {"from": "products", "localField": "productId", "foreignField": "_id", "as": "productDetails"}}, {"$unwind": "$productDetails"},
        {"$project": {"_id": 0, "warehouseId": 1, "warehouseName": "$warehouseDetails.name", "productId": 1, "productName": "$productDetails.name", "quantityTotal": 1, "quantityAllocatedForOrders": 1, "quantityAvailable": {"$subtract": ["$quantityTotal", "$quantityAllocatedForOrders"]}}},
        {"$sort": {"warehouseName": 1, "productName": 1}}
    ]
    return _list("warehouseInventory", pipeline)


# 18. Monitor delayed deliveries
def monitor_delayed_deliveries(now=None):
    if now is None:
        now = datetime.now()
    pipeline = [
        {"$match": {"scheduledDate": {"$lt": now}, "status": {"$nin": ["delivered", "received", "adjusted"]}}},
        {"$lookup": {"from": "orders", "localField": "orderId", "foreignField": "_id", "as": "orderDetails"}}, {"$unwind": "$orderDetails"},
        {"$lookup": {"from": "sellers", "localField": "sellerId", "foreignField": "_id", "as": "sellerDetails"}}, {"$unwind": "$sellerDetails"},
        {"$project": {"_id": 0, "deliveryId": "$_id", "orderId": 1, "sellerId": 1, "sellerName": "$sellerDetails.name", "scheduledDate": 1, "shippedAt": 1, "status": 1, "items": 1}},
        {"$sort": {"scheduledDate": 1}}
    ]
    return _list("deliveries", pipeline)
