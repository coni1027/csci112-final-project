"""Backend query functions for the FMCG Product Distribution System.

The aggregation pipelines follow Milestone 2 access patterns.
"""
from datetime import datetime, timedelta
from uuid import uuid4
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
def check_order_availability(seller_id, order_id=None):
    pipeline = [
        {"$match": {"sellerId": seller_id, **({"_id": order_id} if order_id is not None else {})}},
        {"$unwind": "$items"},
        {"$lookup": {"from": "products", "localField": "items.productId", "foreignField": "_id", "as": "productDetails"}},
        {"$unwind": "$productDetails"},
        {"$lookup": {"from": "warehouseInventory", "let": {"warehouseId": "$assignedWarehouseId", "productId": "$items.productId"}, "pipeline": [{"$match": {"$expr": {"$and": [{"$eq": ["$warehouseId", "$$warehouseId"]}, {"$eq": ["$productId", "$$productId"]}]}}}], "as": "inventoryDetails"}},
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
        {"$match": {"warehouseAllocations.warehouseId": warehouse_id, "warehouseAllocations.status": {"$in": ["allocated", "scheduled", "in transit"]}}},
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
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("quantity must be greater than zero")
    def operation(session):
        order = db.orders.find_one({"_id": order_id, "status": "approved", "workflowVersion": 1}, session=session)
        if not order:
            raise ValueError("Use an order approved through the updated interface; historical orders require reconciliation.")
        if warehouse_id != order["assignedWarehouseId"]:
            assigned = db.warehouseInventory.find_one({"warehouseId": order["assignedWarehouseId"], "productId": product_id}, session=session)
            if assigned and assigned["quantityTotal"] > assigned["quantityAllocatedForOrders"]:
                raise ValueError("Allocate available stock from the assigned warehouse first.")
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
             "$push": {"warehouseAllocations": {"productId": product_id, "warehouseId": warehouse_id, "quantity": quantity, "status": "allocated", "allocationId": uuid4().hex}}}, session=session)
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
        {"$lookup": {"from": "warehouseInventory", "let": {"warehouseId": "$assignedWarehouseId", "productId": "$items.productId"}, "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$warehouseId", "$$warehouseId"]}, {"$eq": ["$productId", "$$productId"]}]}}}
        ], "as": "inventoryDetails"}},
        {"$unwind": {"path": "$inventoryDetails", "preserveNullAndEmptyArrays": True}},
        {"$lookup": {"from": "orders", "let": {"sellerId": "$sellerId", "productId": "$items.productId", "currentOrderId": "$_id"}, "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$sellerId", "$$sellerId"]}, {"$ne": ["$_id", "$$currentOrderId"]}, {"$eq": ["$status", "approved"]}]}}},
            {"$unwind": "$items"}, {"$match": {"$expr": {"$eq": ["$items.productId", "$$productId"]}}}, {"$sort": {"orderDate": -1}},
            {"$project": {"_id": 0, "orderId": "$_id", "orderDate": 1, "requestedQty": "$items.requestedQty", "allocatedQty": "$items.allocatedQty", "unfulfilledQty": "$items.unfulfilledQty", "orderStatus": "$status"}}
        ], "as": "previousFulfillments"}},
        {"$project": {"_id": 0, "orderId": "$_id", "sellerId": 1, "sellerName": "$sellerDetails.name", "productId": "$items.productId", "productName": "$productDetails.name", "requestedQty": "$items.requestedQty", "unitsSold": {"$ifNull": ["$salesDetails.items.unitsSold", 0]}, "remainingStock": {"$ifNull": ["$salesDetails.items.remainingStock", 0]}, "supplyStatus": {"$ifNull": ["$salesDetails.items.supplyStatus", {"$cond": [{"$ne": [{"$ifNull": ["$salesDetails._id", None]}, None]}, "Not classified", "No Report"]}]}, "availableWarehouseStock": {"$subtract": [{"$ifNull": ["$inventoryDetails.quantityTotal", 0]}, {"$ifNull": ["$inventoryDetails.quantityAllocatedForOrders", 0]}]}, "previousFulfillments": 1}}
    ]
    return _list("orders", pipeline)


# 13. Submit restock order (seller's assigned warehouse is fetched from DB)
def submit_restock_order(seller_id, items):
    seller = db.sellers.find_one({"_id": seller_id}, {"assignedWarehouseId": 1})
    if not seller:
        raise ValueError("Seller not found.")
    if not items:
        raise ValueError("At least one item is required.")
    ids = [item["productId"] for item in items]
    if len(set(ids)) != len(ids) or any(type(item["requestedQty"]) is not int or item["requestedQty"] <= 0 for item in items):
        raise ValueError("Use unique products and positive integer quantities.")
    if db.products.count_documents({"_id": {"$in": ids}}) != len(ids):
        raise ValueError("Unknown product.")
    order = {"sellerId": seller_id, "assignedWarehouseId": seller["assignedWarehouseId"], "orderDate": datetime.now(), "status": "pending", "fulfillmentStatus": "unfulfilled", "items": [], "warehouseAllocations": []}
    for item in items:
        order["items"].append({"productId": item["productId"], "requestedQty": int(item["requestedQty"]), "approvedQty": 0, "allocatedQty": 0, "unfulfilledQty": 0})
    result = db.orders.insert_one(order)
    return db.orders.find_one({"_id": result.inserted_id})


# 14. Submit sales report
def submit_sales_report(seller_id, sales_period, items):
    if not items:
        raise ValueError("At least one item is required.")
    if not db.sellers.find_one({"_id": seller_id}):
        raise ValueError("Seller not found.")
    if sales_period["startDate"] > sales_period["endDate"]:
        raise ValueError("Invalid reporting period.")
    ids = [item["productId"] for item in items]
    if len(set(ids)) != len(ids) or db.products.count_documents({"_id": {"$in": ids}}) != len(ids):
        raise ValueError("Use unique, existing products.")
    if any(type(item[k]) is not int or item[k] < 0 for item in items for k in ("unitsSold", "remainingStock")):
        raise ValueError("Sales quantities must be nonnegative integers.")
    # Store the classification at submission; AP5 continues to calculate the current status.
    since = datetime.now() - timedelta(days=30)
    totals = {}
    for delivery in db.deliveries.find({"sellerId": seller_id, "status": {"$in": ["received", "adjusted"]}, "receivedAt": {"$gte": since}}):
        for line in delivery["items"]:
            pid = line["productId"]
            totals[pid] = totals.get(pid, 0) + (line.get("receivedQty") or 0)
    report = {"sellerId": seller_id, "salesPeriod": sales_period, "submittedAt": datetime.now(), "items": []}
    for item in items:
        total = totals.get(item["productId"], 0)
        remaining = item["remainingStock"]
        supply = "No Deliveries" if total == 0 else "Oversupplied" if remaining >= total * 0.5 else "Undersupplied" if remaining <= total * 0.1 else "Balanced"
        report["items"].append({"productId": item["productId"], "unitsSold": item["unitsSold"], "remainingStock": remaining, "supplyStatus": supply})
    result = db.salesReports.insert_one(report)
    return db.salesReports.find_one({"_id": result.inserted_id})


# 15. Record delivery receipt/discrepancy and update order fulfillment status
# Delivery update is guarded by a transaction so the delivery and order stay consistent.
def record_delivery_receipt(delivery_id, product_id, received_qty, discrepancy_reason=None):
    """Compatibility wrapper for single-item deliveries; use receive_delivery for multiple items."""
    return receive_delivery(delivery_id, {product_id: received_qty}, {product_id: discrepancy_reason})


# 16. Backorders and resolve one unfulfilled quantity with stock reservation
def list_unfulfilled_quantities():
    pipeline = [
        {"$match": {"status": "approved", "items.unfulfilledQty": {"$gt": 0}}}, {"$unwind": "$items"},
        {"$match": {"items.unfulfilledQty": {"$gt": 0}}},
        {"$project": {"_id": 0, "orderId": "$_id", "sellerId": 1, "productId": "$items.productId", "unfulfilledQty": "$items.unfulfilledQty", "fulfillmentStatus": 1}}
    ]
    return _list("orders", pipeline)


def resolve_unfulfilled_quantity(order_id, product_id, warehouse_id, quantity):
    return allocate_stock(order_id, product_id, warehouse_id, quantity)


def cancel_unfulfilled_quantity(order_id, product_id, reason="Cancelled due to unavailable stock", release_reserved=False):
    if not reason.strip():
        raise ValueError("A cancellation reason is required.")
    def operation(session):
        order = db.orders.find_one({"_id": order_id, "status": "approved", "workflowVersion": 1}, session=session)
        if not order:
            raise ValueError("Use an order approved through the updated interface.")
        item = next((i for i in order["items"] if i["productId"] == product_id), None)
        if not item:
            raise ValueError("Product not found in order.")
        pending = item["unfulfilledQty"]
        released = 0
        for a in order["warehouseAllocations"]:
            if not release_reserved or a["productId"] != product_id or a["status"] != "allocated":
                continue
            qty = a["quantity"]
            result = db.warehouseInventory.update_one(
                {"productId": product_id, "warehouseId": a["warehouseId"], "quantityAllocatedForOrders": {"$gte": qty}},
                {"$inc": {"quantityAllocatedForOrders": -qty}, "$set": {"updatedAt": datetime.now()}}, session=session)
            if result.modified_count != 1:
                raise ValueError("Reservation mismatch; cancellation aborted.")
            a["status"] = "cancelled"
            released += qty
        if pending + released <= 0:
            raise ValueError("No cancellable quantity.")
        item["unfulfilledQty"] = 0
        item["allocatedQty"] -= released
        item["cancelledQty"] = item.get("cancelledQty", 0) + pending + released
        item["cancellationReason"] = reason
        db.orders.update_one({"_id": order_id}, {"$set": {"items": order["items"], "warehouseAllocations": order["warehouseAllocations"]}}, session=session)
        return True
    return _transaction(operation)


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
        {"$match": {"scheduledDate": {"$type": "date", "$lt": now}, "$or": [{"status": {"$in": ["scheduled", "in transit"]}}, {"status": {"$in": ["received", "adjusted", "rejected", "delivered"]}, "receivedAt": {"$type": "date"}, "$expr": {"$gt": ["$receivedAt", "$scheduledDate"]}}]}},
        {"$lookup": {"from": "orders", "localField": "orderId", "foreignField": "_id", "as": "orderDetails"}}, {"$unwind": "$orderDetails"},
        {"$lookup": {"from": "sellers", "localField": "sellerId", "foreignField": "_id", "as": "sellerDetails"}}, {"$unwind": "$sellerDetails"},
        {"$project": {"_id": 0, "deliveryId": "$_id", "orderId": 1, "sellerId": 1, "sellerName": "$sellerDetails.name", "scheduledDate": 1, "shippedAt": 1, "receivedAt": 1, "status": 1, "items": 1}},
        {"$sort": {"scheduledDate": 1}}
    ]
    return _list("deliveries", pipeline)


# Workflow: approval, scheduling, dispatch, and whole-delivery receipt.


def approve_restock_order(order_id, approved_quantities, note="", reject=False):
    order = db.orders.find_one({"_id": order_id, "status": "pending"})
    if not order:
        raise ValueError("Pending order not found.")
    if order.get("warehouseAllocations") or any(i.get("allocatedQty", 0) for i in order["items"]):
        raise ValueError("Pending order already has allocations; reconcile first.")
    if not reject and set(approved_quantities) != {i["productId"] for i in order["items"]}:
        raise ValueError("Enter an approved quantity for every product.")
    items = []
    for original in order["items"]:
        qty = 0 if reject else approved_quantities[original["productId"]]
        if type(qty) is not int or not 0 <= qty <= original["requestedQty"]:
            raise ValueError("Approved quantity must be within the requested quantity.")
        items.append({**original, "approvedQty": qty, "allocatedQty": 0, "unfulfilledQty": qty})
    approved = not reject and any(i["approvedQty"] for i in items)
    changes = {"items": items, "status": "approved" if approved else "rejected", "fulfillmentStatus": "unfulfilled", "reviewNote": note, "workflowVersion": 1}
    if approved:
        changes["approvedAt"] = datetime.now()
    if db.orders.update_one({"_id": order_id, "status": "pending"}, {"$set": changes}).modified_count != 1:
        raise ValueError("Order was already reviewed. Refresh and retry.")
    return True


def _transaction(operation):
    with client.start_session() as session:
        return session.with_transaction(operation)


def _set_allocation_state(order, delivery, old, new, session):
    """Match new allocation IDs; legacy seed allocations are matched by product/warehouse/qty."""
    allocations = order["warehouseAllocations"]
    used = set()
    for item in delivery["items"]:
        ids = item.get("allocationIds")
        matches = [index for index, a in enumerate(allocations) if index not in used and a["status"] == old and a["productId"] == item["productId"] and a["warehouseId"] == item["warehouseId"] and (a.get("allocationId") in ids if ids else a["quantity"] == item["quantity"])]
        if not matches or (not ids and len(matches) != 1) or (ids and len(matches) != len(ids)) or sum(allocations[i]["quantity"] for i in matches) != item["quantity"]:
            raise ValueError("Delivery allocation does not match order; reconcile existing records first.")
        for index in matches:
            allocations[index]["status"] = new
            used.add(index)
    return allocations


def schedule_delivery(order_id, warehouse_id, scheduled_date):
    def operation(session):
        order = db.orders.find_one({"_id": order_id, "status": "approved", "workflowVersion": 1}, session=session)
        if not order:
            raise ValueError("Approved order not found.")
        if db.deliveries.find_one({"orderId": order_id, "items.warehouseId": warehouse_id, "status": {"$in": ["scheduled", "in transit"]}}, session=session):
            raise ValueError("Complete the existing delivery for this warehouse first.")
        allocations = order["warehouseAllocations"]
        grouped = {}
        for a in allocations:
            if a["warehouseId"] == warehouse_id and a["status"] == "allocated":
                a.setdefault("allocationId", uuid4().hex)
                entry = grouped.setdefault(a["productId"], {"productId": a["productId"], "warehouseId": warehouse_id, "quantity": 0, "allocationIds": []})
                entry["quantity"] += a["quantity"]
                entry["allocationIds"].append(a["allocationId"])
                a["status"] = "scheduled"
        if not grouped:
            raise ValueError("No unscheduled allocations at this warehouse.")
        db.orders.update_one({"_id": order_id}, {"$set": {"warehouseAllocations": allocations}}, session=session)
        delivery = {"orderId": order_id, "sellerId": order["sellerId"], "status": "scheduled", "scheduledDate": scheduled_date, "shippedAt": None, "receivedAt": None, "items": list(grouped.values())}
        return db.deliveries.insert_one(delivery, session=session).inserted_id
    return _transaction(operation)


def dispatch_delivery(delivery_id):
    def operation(session):
        delivery = db.deliveries.find_one({"_id": delivery_id, "status": "scheduled"}, session=session)
        if not delivery:
            raise ValueError("Only scheduled deliveries can be dispatched.")
        order = db.orders.find_one({"_id": delivery["orderId"]}, session=session)
        if not order or order.get("workflowVersion") != 1 or not all(i.get("allocationIds") for i in delivery["items"]):
            raise ValueError("Historical delivery requires reconciliation before updates.")
        allocations = _set_allocation_state(order, delivery, "scheduled", "in transit", session)
        for item in delivery["items"]:
            qty = item["quantity"]
            result = db.warehouseInventory.update_one({"productId": item["productId"], "warehouseId": item["warehouseId"], "quantityTotal": {"$gte": qty}, "quantityAllocatedForOrders": {"$gte": qty}}, {"$inc": {"quantityTotal": -qty, "quantityAllocatedForOrders": -qty}, "$set": {"updatedAt": datetime.now()}}, session=session)
            if result.modified_count != 1:
                raise ValueError("Insufficient reserved stock; nothing dispatched.")
        db.orders.update_one({"_id": order["_id"]}, {"$set": {"warehouseAllocations": allocations}}, session=session)
        db.deliveries.update_one({"_id": delivery_id, "status": "scheduled"}, {"$set": {"status": "in transit", "shippedAt": datetime.now()}}, session=session)
        return True
    return _transaction(operation)


def receive_delivery(delivery_id, received_quantities, reasons=None):
    reasons = reasons or {}
    def operation(session):
        delivery = db.deliveries.find_one({"_id": delivery_id, "status": "in transit"}, session=session)
        if not delivery:
            raise ValueError("Only in-transit deliveries can be received.")
        order = db.orders.find_one({"_id": delivery["orderId"]}, session=session)
        if not order or order.get("workflowVersion") != 1 or not all(i.get("allocationIds") for i in delivery["items"]):
            raise ValueError("Historical delivery requires reconciliation before updates.")
        if set(received_quantities) != {i["productId"] for i in delivery["items"]}:
            raise ValueError("Enter receipt quantities for all items together.")
        allocations = _set_allocation_state(order, delivery, "in transit", "delivered", session)
        adjusted = False
        for item in delivery["items"]:
            pid = item["productId"]
            qty = received_quantities[pid]
            if type(qty) is not int or not 0 <= qty <= item["quantity"]:
                raise ValueError("Received quantity must be between zero and shipped quantity.")
            item["receivedQty"] = qty
            if qty < item["quantity"]:
                reason = (reasons.get(pid) or "").strip()
                if not reason:
                    raise ValueError("Enter a reason for every shortage.")
                item["discrepancy"] = {"quantity": item["quantity"] - qty, "reason": reason}
                adjusted = True
        status = "rejected" if not any(received_quantities.values()) else "adjusted" if adjusted else "received"
        db.deliveries.update_one({"_id": delivery_id}, {"$set": {"status": status, "receivedAt": datetime.now(), "items": delivery["items"], "reconciliationStatus": "open" if adjusted else "not required"}}, session=session)
        received = {}
        for doc in db.deliveries.find({"orderId": order["_id"], "status": {"$in": ["received", "adjusted"]}}, session=session):
            for item in doc["items"]:
                pid = item["productId"]
                received[pid] = received.get(pid, 0) + item.get("receivedQty", 0)
        full = all(received.get(i["productId"], 0) >= i["approvedQty"] for i in order["items"])
        fulfillment = "fulfilled" if full else "partially fulfilled" if any(received.values()) else "unfulfilled"
        db.orders.update_one({"_id": order["_id"]}, {"$set": {"warehouseAllocations": allocations, "fulfillmentStatus": fulfillment}}, session=session)
        return {"status": status, "fulfillmentStatus": fulfillment}
    return _transaction(operation)
