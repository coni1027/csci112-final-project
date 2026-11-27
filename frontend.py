from datetime import date, datetime, time, timedelta
import json
import streamlit as st

# app layout
st.set_page_config(page_title="FMCG Distribution", layout="wide", initial_sidebar_state="locked")

# sidebar nav
st.sidebar.title("FMCG Distribution")
page = st.sidebar.radio("Navigation", ["Orders", "Inventory", "Deliveries", "Sales Reports"])

# connect to mongodb and retrieve records
try:
    from backend.database import db, test_connection
    from backend import queries as q
    test_connection()
    records = {name: list(db[name].find()) for name in ("products", "warehouses", "sellers", "orders", "deliveries", "warehouseInventory", "salesReports")}
except Exception as exc:
    st.error(f"Could not load MongoDB records ({type(exc).__name__}). Check .env, permissions and IP access.")
    st.stop()

# confirmation
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

# organize records by id
products = {d["_id"]: d["name"] for d in records["products"]}
sellers = {d["_id"]: d for d in records["sellers"]}
warehouses = {d["_id"]: d["name"] for d in records["warehouses"]}
orders = {d["_id"]: d for d in records["orders"]}
deliveries = {d["_id"]: d for d in records["deliveries"]}

# helper functions for record display and db operations
def name(mapping, key):
    return mapping.get(key, str(key))

# reusable table for readability when displaying records
def table(rows):
    if not rows:
        st.info("No matching records.")
        return
    display_rows = []
    for row in rows:
        display_row = {}
        for key, value in row.items():
            if isinstance(value, (dict, list)):
                value = json.dumps(value, default=str)
            elif value is not None and not isinstance(value, (int, float, bool, str, datetime, date)):
                value = str(value)
            display_row[key] = value
        display_rows.append(display_row)
    st.dataframe(display_rows, hide_index=True, width="stretch")

# dropdowns and handling of empty selections
def pick(label, ids, formatter, key):
    ids = list(ids)
    if not ids:
        st.info(f"No options for {label.lower()}.")
        return None
    return st.selectbox(label, ids, format_func=formatter, key=key)

# format labels for sellers, orders, and deliveries
def seller_label(sid):
    return sellers[sid]["name"]

def order_label(oid):
    o = orders[oid]
    return f"{oid} | {sellers.get(o['sellerId'], {}).get('name', o['sellerId'])} | {o['status']}"

def delivery_label(did):
    d = deliveries[did]
    wh = ', '.join(sorted({name(warehouses, i['warehouseId']) for i in d['items']}))
    return f"{did} | {wh} | {d['status']}"

# warehouse inventory and available stock
def inventory_rows():
    return [{"warehouseId": i["warehouseId"], "warehouseName": name(warehouses, i["warehouseId"]), "productId": i["productId"], "productName": name(products, i["productId"]), "quantityTotal": i["quantityTotal"], "quantityAllocatedForOrders": i["quantityAllocatedForOrders"], "quantityAvailable": i["quantityTotal"] - i["quantityAllocatedForOrders"]} for i in records["warehouseInventory"]]

# run backend queries and retrieval errors
def query(fn, *args):
    try:
        return getattr(q, fn)(*args)
    except Exception as exc:
        st.error(f"{fn} failed ({type(exc).__name__}). Check backend and schema.")
        return []

# database updates
def action(fn, *args):
    try:
        result = getattr(q, fn)(*args)
        if result is False or result is None:
            st.error("No change was made. Refresh and try again.")
            return
        st.session_state.flash = "Operation completed successfully."
        st.rerun()
    except ValueError as exc:
        st.error(str(exc))
    except Exception as exc:
        st.error(f"Operation failed ({type(exc).__name__}). Check database permissions and consistency.")

# orders page for submitting, reviewing, and tracking restock requests
if page == "Orders":
    st.title("Order Management")
    new, review, history = st.tabs(["New restock request", "Review requests", "Order history"])
    # submit restock req
    with new:
        st.subheader("Available products")
        available = query("view_available_products")
        table(available)
        seller = pick("Seller", sellers, seller_label, "new_seller")
        if seller is not None:
            st.caption(f"Assigned warehouse: {name(warehouses, sellers[seller]['assignedWarehouseId'])}")
        selected = st.multiselect("Products", [r["productId"] for r in available if r["productId"] in products], format_func=lambda p: products[p], key="new_products")
        with st.form("new_order"):
            items = [{"productId": p, "requestedQty": int(st.number_input(products[p], min_value=1, value=100, step=1, key=f"new_{p}"))} for p in selected]
            if st.form_submit_button("Submit restock request", disabled=seller is None or not items):
                action("submit_restock_order", seller, items)
    # review seller history and approve, adjust, or reject requests
    with review:
        oid = pick("Pending order", [i for i,o in orders.items() if o["status"] == "pending"], order_label, "review_order")
        if oid is not None:
            o = orders[oid]
            st.subheader("Review information")
            table(query("review_restock_request", oid))
            st.caption("Previous deliveries")
            table([{"orderId": d["orderId"], "status": d["status"], "receivedAt": d.get("receivedAt"), "items": d["items"]} for d in deliveries.values() if d["sellerId"] == o["sellerId"]])
            st.caption("Previous sales reports")
            table(query("seller_sales_history", o['sellerId']))
            with st.expander("Calculated supply status (last 30 days)"):
                table(query("identify_supply_status", o['sellerId']))
            with st.expander("Check requested quantities against assigned warehouse"):
                table(query("check_order_availability", o['sellerId'], oid))
            with st.form("review_form"):
                quantities = {i['productId']: int(st.number_input(f"Approved: {name(products, i['productId'])}", min_value=0, max_value=i['requestedQty'], value=i['requestedQty'], step=1, key=f"approve_{oid}_{i['productId']}")) for i in o['items']}
                note = st.text_input("Review note")
                left,right = st.columns(2)
                approve = left.form_submit_button("Approve / adjust")
                reject = right.form_submit_button("Reject")
                if approve or reject:
                    action("approve_restock_order", oid, quantities, note, reject)
    # view seller orders, allocations, and deliveries
    with history:
        sid = pick("Seller", sellers, seller_label, "history_seller")
        if sid is not None:
            table(query("view_seller_orders", sid))
            oid = pick("Order details", [i for i,o in orders.items() if o['sellerId']==sid], order_label, "details_order")
            if oid is not None:
                o = orders[oid]
                table([{**i,"productName":name(products,i['productId'])} for i in o['items']])
                st.caption("Warehouse allocations")
                table([{**a,"warehouseName":name(warehouses,a['warehouseId']),"productName":name(products,a['productId'])} for a in o['warehouseAllocations']])
                st.caption("Delivery tracking")
                table(query("track_deliveries", oid, sid))

# inventory page to monitor stock, allocate products, and manage backorders
elif page == "Inventory":
    st.title("Warehouse Inventory")
    st.caption("Historical orders are view-only until reconciled.")
    overview, allocation, backorders = st.tabs(["Stock overview", "Allocate approved orders", "Backorders"])
    # view warehouse stock and orders waiting fulfullment
    with overview:
        pid = pick("Product", products, lambda p: products[p], "inventory_product")
        summary = query("warehouse_stock_summary")
        if pid is not None:
            result = query("product_inventory_across_warehouses", pid)
            if result:
                st.write("Available across warehouses:", result[0].get("totalAvailableStock", 0))
                table(result[0].get("warehouses", []))
        with st.expander("All warehouse stock"):
            table(summary)
        with st.expander("Low-stock products"):
            table(query("identify_low_stock_products"))
        wid = pick("Warehouse awaiting fulfillment", warehouses, lambda w: warehouses[w], "await_wh")
        if wid is not None:
            table(query("approved_orders_awaiting_warehouse", wid))
    # reserve stock for approved orders
    with allocation:
        oid = pick("Approved order", [i for i,o in orders.items() if o['status']=='approved' and o.get('workflowVersion') == 1 and any(x.get('unfulfilledQty',0)>0 for x in o['items'])], order_label, "alloc_order")
        if oid is not None:
            o = orders[oid]
            needs = {i['productId']:i['unfulfilledQty'] for i in o['items'] if i.get('unfulfilledQty',0)>0}
            pid = pick("Product to allocate", needs, lambda p:name(products,p), "alloc_product")
            if pid is not None:
                st.write("Unallocated units:", needs[pid])
                assigned=o['assignedWarehouseId']
                stocks=[r for r in inventory_rows() if r['productId']==pid]
                st.caption(f"Assigned warehouse: {name(warehouses, assigned)}")
                table([r for r in stocks if r['warehouseId']==assigned])
                st.caption("Alternative warehouses with stock")
                table(query("alternative_warehouses",pid,assigned))
                # Limit choices to assigned warehouse while it has stock; alternatives cover the remainder.
                assigned_stock=next((r['quantityAvailable'] for r in stocks if r['warehouseId']==assigned),0)
                eligible={r['warehouseId']:r['quantityAvailable'] for r in stocks if r['quantityAvailable']>0 and (assigned_stock<=0 or r['warehouseId']==assigned)}
                wid=pick("Allocate from",eligible,lambda w:f"{name(warehouses,w)} ({eligible[w]} available)","alloc_wh")
                if wid is not None:
                    limit=min(needs[pid],eligible[wid])
                    qty=int(st.number_input("Quantity to reserve",min_value=1,max_value=limit,value=limit,step=1,key=f"allocqty_{oid}_{pid}_{wid}_{limit}"))
                    if st.button("Reserve stock"):
                        action("allocate_stock",oid,pid,wid,qty)
    # view and cancel outstanding quantities
    with backorders:
        table(query("list_unfulfilled_quantities"))
        st.caption("Allocate backorders or cancel outstanding quantities here.")
        oid=pick("Order with unallocated units",[i for i,o in orders.items() if o['status']=='approved' and o.get('workflowVersion') == 1 and (any(x.get('unfulfilledQty',0)>0 for x in o['items']) or any(a['status']=='allocated' for a in o['warehouseAllocations']))],order_label,"cancel_order")
        if oid is not None:
            pid=pick("Cancel unallocated product quantity",[i['productId'] for i in orders[oid]['items'] if i.get('unfulfilledQty',0)>0 or any(a['productId']==i['productId'] and a['status']=='allocated' for a in orders[oid]['warehouseAllocations'])],lambda p:name(products,p),"cancel_product")
            reason=st.text_input("Cancellation reason", key="cancel_reason")
            release=st.checkbox("Also release unscheduled reservations", key="release_reserved")
            if st.button("Cancel selected outstanding quantity",disabled=pid is None or not reason.strip()):
                action("cancel_unfulfilled_quantity",oid,pid,reason,release)

# deliveries page for scheduling, dispatching, and receiving deliveries
elif page == "Deliveries":
    st.title("Delivery Management")
    schedule, tracking, delays = st.tabs(["Schedule delivery", "Track and receive", "Delayed deliveries"])
    # schedule deliveries from reserved warehouse stock
    with schedule:
        oid=pick("Order with reserved stock",[i for i,o in orders.items() if o['status']=='approved' and o.get('workflowVersion') == 1 and any(a['status']=='allocated' for a in o['warehouseAllocations'])],order_label,"schedule_order")
        if oid is not None:
            o=orders[oid]
            wid=pick("Origin warehouse",sorted({a['warehouseId'] for a in o['warehouseAllocations'] if a['status']=='allocated'},key=str),lambda w:name(warehouses,w),"schedule_wh")
            if wid is not None:
                table([a for a in o['warehouseAllocations'] if a['warehouseId']==wid and a['status']=='allocated'])
                day=st.date_input("Scheduled date",value=date.today(),min_value=date.today(),key="schedule_date")
                hour=st.time_input("Scheduled time",value=time(9,0),key="schedule_time")
                if st.button("Schedule delivery"):
                    action("schedule_delivery",oid,wid,datetime.combine(day,hour))
    # track deliveries and record actual received quantities
    with tracking:
        table([{"deliveryId":d['_id'],"orderId":d['orderId'],"warehouse":', '.join(sorted({name(warehouses,i['warehouseId']) for i in d['items']})),"status":d['status'],"scheduledDate":d.get('scheduledDate'),"receivedAt":d.get('receivedAt')} for d in deliveries.values()])
        did=pick("Select delivery",deliveries,delivery_label,"delivery_select")
        if did is not None:
            d=deliveries[did]
            table([{**i,"productName":name(products,i['productId'])} for i in d['items']])
            if d['status'] in ('scheduled', 'in transit') and (orders.get(d['orderId'], {}).get('workflowVersion') != 1 or not all(i.get('allocationIds') for i in d['items'])):
                st.info('Historical delivery: view only until the database owner reconciles its allocations.')
            elif d['status']=='scheduled':
                if st.button("Dispatch delivery"):
                    action("dispatch_delivery",did)
            elif d['status']=='in transit':
                with st.form("receive_delivery_form"):
                    received,reasons={},{}
                    for i in d['items']:
                        pid=i['productId']
                        received[pid]=int(st.number_input(f"Received: {name(products,pid)}",min_value=0,max_value=i['quantity'],value=i['quantity'],step=1,key=f"received_{did}_{pid}"))
                        reasons[pid]=st.text_input(f"Discrepancy reason (if short): {name(products,pid)}",key=f"reason_{did}_{pid}")
                    if st.form_submit_button("Confirm receipt of all items"):
                        action("receive_delivery",did,received,reasons)
            else:
                st.caption("This delivery has already been closed. Recorded discrepancies remain visible.")
    # monitor overdue and late deliveries
    with delays:
        table(query("monitor_delayed_deliveries"))

# sales report page to submit reports and review seller supply status
else:
    st.title("Sales Reports")
    submit, history = st.tabs(["Submit report", "Sales history and supply status"])
    with submit:
        sid=pick("Seller",sellers,seller_label,"report_seller")
        pids=st.multiselect("Products",list(products),format_func=lambda p:products[p],key="report_products")
        with st.form("sales_report_form"):
            left,right=st.columns(2)
            start=left.date_input("Period start",value=date.today()-timedelta(days=7))
            end=right.date_input("Period end",value=date.today())
            items=[]
            for p in pids:
                st.write(products[p]); left,right=st.columns(2)
                items.append({"productId":p,"unitsSold":int(left.number_input("Units sold",min_value=0,step=1,key=f"sold_{p}")),"remainingStock":int(right.number_input("Remaining stock",min_value=0,step=1,key=f"remaining_{p}"))})
            if st.form_submit_button("Submit sales report",disabled=sid is None or not items):
                if start > end or end > date.today():
                    st.error("Select a valid reporting period ending today or earlier.")
                else:
                    action("submit_sales_report",sid,{"startDate":datetime.combine(start,time.min),"endDate":datetime.combine(end,time.min)},items)
    with history:
        sid=pick("Seller",sellers,seller_label,"sales_history_seller")
        if sid is not None:
            table(query("seller_sales_history",sid))
            st.subheader("Supply status (last 30 days)")
            table(query("identify_supply_status",sid))
