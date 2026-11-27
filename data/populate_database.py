from datetime import datetime
from pymongo import MongoClient

uri = "mongodb+srv://database_user:csci112finalproject@fmcg-cluster.qen7q0i.mongodb.net/"
client = MongoClient(uri)
db = client["fmcg_distribution"]

# helper function for rerunning, clears all collections first
collectionNames = [
    "products",
    "warehouses",
    "warehouseInventory",
    "sellers",
    "orders",
    "deliveries",
    "salesReports"
]

def clearDB():
    for name in collectionNames:
        db[name].delete_many({})

# clear first so rerunning doesn't give duplicate id errors
clearDB()


# -------------------
# products
# lowStockThreshold is the minimum available stock before a product is flagged as low stock
# -------------------
db["products"].insert_many([
    {
        "_id": "1111111abc111",
        "brand": "Oreo",
        "name": "Oreo Strawberry Creme 105g",
        "category": "Food",
        "lowStockThreshold": 100
    },
    {
        "_id": "1111111abc112",
        "brand": "Oreo",
        "name": "Oreo Original 133g",
        "category": "Food",
        "lowStockThreshold": 100
    },
    {
        "_id": "1111111abc113",
        "brand": "Toblerone",
        "name": "Toblerone Milk Chocolate 100g",
        "category": "Food",
        "lowStockThreshold": 50
    },
    {
        "_id": "1111111abc114",
        "brand": "Tang",
        "name": "Tang Orange 20g",
        "category": "Beverage",
        "lowStockThreshold": 200
    },
    {
        "_id": "1111111abc115",
        "brand": "Eden",
        "name": "Eden Original Cheese 165g",
        "category": "Food",
        "lowStockThreshold": 80
    }
])


# -------------------
# warehouses
# -------------------
db["warehouses"].insert_many([
    {
        "_id": "2222222abc222",
        "name": "Quezon City Warehouse",
        "address": "Katipunan Avenue, Loyola Heights, Quezon City"
    },
    {
        "_id": "2222222abc223",
        "name": "Pasig Warehouse",
        "address": "Ortigas Avenue, Ugong, Pasig City"
    },
    {
        "_id": "2222222abc224",
        "name": "Makati Warehouse",
        "address": "Chino Roces Avenue, Makati City"
    }
])


# -------------------
# sellers
# each seller has one assigned warehouse they get stock from
# -------------------
db["sellers"].insert_many([
    {
        "_id": "4444444abc444",
        "name": "7-Eleven - 101 Xavierville",
        "address": "Unit 112, 101 Xavierville Ave, Quezon City, 1108 Metro Manila",
        "assignedWarehouseId": "2222222abc222"
    },
    {
        "_id": "4444444abc445",
        "name": "Puregold - Pasig",
        "address": "Ortigas Avenue Extension, Pasig City",
        "assignedWarehouseId": "2222222abc223"
    },
    {
        "_id": "4444444abc446",
        "name": "Alfamart - Makati Avenue",
        "address": "Makati Avenue, Poblacion, Makati City",
        "assignedWarehouseId": "2222222abc224"
    }
])


# -------------------
# warehouse inventory
# one document per product per warehouse
# available stock = quantityTotal - quantityAllocatedForOrders
# allocated stock comes from orders 556 and 559, which are allocated but not yet delivered
# -------------------
time = datetime(2026, 11, 24, 18, 0, 0)
db["warehouseInventory"].insert_many([
    # quezon city warehouse
    {
        "_id": "3333333abc301",
        "productId": "1111111abc111",
        "warehouseId": "2222222abc222",
        "quantityTotal": 300,
        "quantityAllocatedForOrders": 260,      # only 40 available, low stock
        "updatedAt": time
    },
    {
        "_id": "3333333abc302",
        "productId": "1111111abc112",
        "warehouseId": "2222222abc222",
        "quantityTotal": 800,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc303",
        "productId": "1111111abc113",
        "warehouseId": "2222222abc222",
        "quantityTotal": 400,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc304",
        "productId": "1111111abc114",
        "warehouseId": "2222222abc222",
        "quantityTotal": 600,
        "quantityAllocatedForOrders": 200,
        "updatedAt": time
    },
    {
        "_id": "3333333abc305",
        "productId": "1111111abc115",
        "warehouseId": "2222222abc222",
        "quantityTotal": 250,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },

    # pasig warehouse
    {
        "_id": "3333333abc306",
        "productId": "1111111abc111",
        "warehouseId": "2222222abc223",
        "quantityTotal": 900,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc307",
        "productId": "1111111abc112",
        "warehouseId": "2222222abc223",
        "quantityTotal": 1200,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc308",
        "productId": "1111111abc113",
        "warehouseId": "2222222abc223",
        "quantityTotal": 350,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc309",
        "productId": "1111111abc114",
        "warehouseId": "2222222abc223",
        "quantityTotal": 150,
        "quantityAllocatedForOrders": 150,      # nothing available, low stock
        "updatedAt": time
    },
    {
        "_id": "3333333abc310",
        "productId": "1111111abc115",
        "warehouseId": "2222222abc223",
        "quantityTotal": 300,
        "quantityAllocatedForOrders": 80,
        "updatedAt": time
    },

    # makati warehouse
    {
        "_id": "3333333abc311",
        "productId": "1111111abc111",
        "warehouseId": "2222222abc224",
        "quantityTotal": 500,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc312",
        "productId": "1111111abc112",
        "warehouseId": "2222222abc224",
        "quantityTotal": 60,
        "quantityAllocatedForOrders": 0,        # only 60 available, low stock
        "updatedAt": time
    },
    {
        "_id": "3333333abc313",
        "productId": "1111111abc113",
        "warehouseId": "2222222abc224",
        "quantityTotal": 280,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc314",
        "productId": "1111111abc114",
        "warehouseId": "2222222abc224",
        "quantityTotal": 400,
        "quantityAllocatedForOrders": 0,
        "updatedAt": time
    },
    {
        "_id": "3333333abc315",
        "productId": "1111111abc115",
        "warehouseId": "2222222abc224",
        "quantityTotal": 70,
        "quantityAllocatedForOrders": 0,        # only 70 available, low stock
        "updatedAt": time
    }
])


# -------------------
# orders
# status can be pending, approved, or rejected
# fulfillmentStatus can be unfulfilled, partially fulfilled, or fulfilled
# warehouseAllocations status can be allocated or delivered
# -------------------
db["orders"].insert_many([
    # 7-eleven order split across two warehouses since quezon city didn't have enough,
    # still partially fulfilled, already delivered
    {
        "_id": "5555555abc555",
        "sellerId": "4444444abc444",
        "assignedWarehouseId": "2222222abc222",
        "orderDate": datetime(2026, 11, 2, 16, 0, 0),
        "status": "approved",
        "fulfillmentStatus": "partially fulfilled",
        "approvedAt": datetime(2026, 11, 2, 17, 30, 0),
        "reviewNote": "Reduced Oreo Original from 500 to 400 based on previous sales report",
        "items": [
            {
                "productId": "1111111abc111",
                "requestedQty": 400,
                "approvedQty": 400,
                "allocatedQty": 360,
                "unfulfilledQty": 40
            },
            {
                "productId": "1111111abc112",
                "requestedQty": 500,
                "approvedQty": 400,
                "allocatedQty": 400,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc222",
                "quantity": 300,
                "status": "delivered"
            },
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc223",
                "quantity": 60,
                "status": "delivered"
            },
            {
                "productId": "1111111abc112",
                "warehouseId": "2222222abc222",
                "quantity": 400,
                "status": "delivered"
            }
        ]
    },

    # 7-eleven order that is allocated but not yet dispatched, awaiting fulfillment at quezon city
    {
        "_id": "5555555abc556",
        "sellerId": "4444444abc444",
        "assignedWarehouseId": "2222222abc222",
        "orderDate": datetime(2026, 11, 22, 10, 0, 0),
        "status": "approved",
        "fulfillmentStatus": "partially fulfilled",
        "approvedAt": datetime(2026, 11, 22, 14, 0, 0),
        "reviewNote": "Approved as requested",
        "items": [
            {
                "productId": "1111111abc111",
                "requestedQty": 300,
                "approvedQty": 300,
                "allocatedQty": 260,
                "unfulfilledQty": 40
            },
            {
                "productId": "1111111abc114",
                "requestedQty": 200,
                "approvedQty": 200,
                "allocatedQty": 200,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc222",
                "quantity": 260,
                "status": "allocated"
            },
            {
                "productId": "1111111abc114",
                "warehouseId": "2222222abc222",
                "quantity": 200,
                "status": "allocated"
            }
        ]
    },

    # 7-eleven order still pending review, used for pipeline 12
    {
        "_id": "5555555abc557",
        "sellerId": "4444444abc444",
        "assignedWarehouseId": "2222222abc222",
        "orderDate": datetime(2026, 11, 26, 9, 0, 0),
        "status": "pending",
        "fulfillmentStatus": "unfulfilled",
        "items": [
            {
                "productId": "1111111abc111",
                "requestedQty": 500,
                "approvedQty": 0,
                "allocatedQty": 0,
                "unfulfilledQty": 0
            },
            {
                "productId": "1111111abc112",
                "requestedQty": 400,
                "approvedQty": 0,
                "allocatedQty": 0,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": []
    },

    # puregold order fully fulfilled and delivered from pasig
    {
        "_id": "5555555abc558",
        "sellerId": "4444444abc445",
        "assignedWarehouseId": "2222222abc223",
        "orderDate": datetime(2026, 11, 6, 11, 0, 0),
        "status": "approved",
        "fulfillmentStatus": "fulfilled",
        "approvedAt": datetime(2026, 11, 6, 15, 0, 0),
        "reviewNote": "Approved as requested",
        "items": [
            {
                "productId": "1111111abc112",
                "requestedQty": 300,
                "approvedQty": 300,
                "allocatedQty": 300,
                "unfulfilledQty": 0
            },
            {
                "productId": "1111111abc113",
                "requestedQty": 150,
                "approvedQty": 150,
                "allocatedQty": 150,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": [
            {
                "productId": "1111111abc112",
                "warehouseId": "2222222abc223",
                "quantity": 300,
                "status": "delivered"
            },
            {
                "productId": "1111111abc113",
                "warehouseId": "2222222abc223",
                "quantity": 150,
                "status": "delivered"
            }
        ]
    },

    # puregold order allocated at pasig, delivery is in transit
    {
        "_id": "5555555abc559",
        "sellerId": "4444444abc445",
        "assignedWarehouseId": "2222222abc223",
        "orderDate": datetime(2026, 11, 24, 13, 0, 0),
        "status": "approved",
        "fulfillmentStatus": "fulfilled",
        "approvedAt": datetime(2026, 11, 24, 16, 0, 0),
        "reviewNote": "Reduced Eden Cheese from 100 to 80 based on previous sales report",
        "items": [
            {
                "productId": "1111111abc114",
                "requestedQty": 150,
                "approvedQty": 150,
                "allocatedQty": 150,
                "unfulfilledQty": 0
            },
            {
                "productId": "1111111abc115",
                "requestedQty": 100,
                "approvedQty": 80,
                "allocatedQty": 80,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": [
            {
                "productId": "1111111abc114",
                "warehouseId": "2222222abc223",
                "quantity": 150,
                "status": "allocated"
            },
            {
                "productId": "1111111abc115",
                "warehouseId": "2222222abc223",
                "quantity": 80,
                "status": "allocated"
            }
        ]
    },

    # alfamart order fully fulfilled and delivered from makati
    {
        "_id": "5555555abc560",
        "sellerId": "4444444abc446",
        "assignedWarehouseId": "2222222abc224",
        "orderDate": datetime(2026, 11, 10, 8, 30, 0),
        "status": "approved",
        "fulfillmentStatus": "fulfilled",
        "approvedAt": datetime(2026, 11, 10, 12, 0, 0),
        "reviewNote": "Approved as requested",
        "items": [
            {
                "productId": "1111111abc111",
                "requestedQty": 200,
                "approvedQty": 200,
                "allocatedQty": 200,
                "unfulfilledQty": 0
            },
            {
                "productId": "1111111abc113",
                "requestedQty": 100,
                "approvedQty": 100,
                "allocatedQty": 100,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc224",
                "quantity": 200,
                "status": "delivered"
            },
            {
                "productId": "1111111abc113",
                "warehouseId": "2222222abc224",
                "quantity": 100,
                "status": "delivered"
            }
        ]
    },

    # alfamart order that got rejected
    {
        "_id": "5555555abc561",
        "sellerId": "4444444abc446",
        "assignedWarehouseId": "2222222abc224",
        "orderDate": datetime(2026, 11, 18, 9, 0, 0),
        "status": "rejected",
        "fulfillmentStatus": "unfulfilled",
        "reviewNote": "Rejected: requested quantity far exceeds recent sales",
        "items": [
            {
                "productId": "1111111abc115",
                "requestedQty": 300,
                "approvedQty": 0,
                "allocatedQty": 0,
                "unfulfilledQty": 0
            }
        ],
        "warehouseAllocations": []
    }
])


# -------------------
# deliveries
# one delivery per warehouse per order
# status can be scheduled, in transit, received, or adjusted (received but with a discrepancy)
# -------------------
db["deliveries"].insert_many([
    # order 555 from quezon city, received but 5 units were damaged
    {
        "_id": "7777777abc777",
        "sellerId": "4444444abc444",
        "orderId": "5555555abc555",
        "status": "adjusted",
        "scheduledDate": datetime(2026, 11, 4, 9, 0, 0),
        "shippedAt": datetime(2026, 11, 4, 7, 30, 0),
        "receivedAt": datetime(2026, 11, 4, 13, 15, 0),
        "items": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc222",
                "quantity": 300,
                "receivedQty": 300
            },
            {
                "productId": "1111111abc112",
                "warehouseId": "2222222abc222",
                "quantity": 400,
                "receivedQty": 395,
                "discrepancy": {
                    "quantity": 5,
                    "reason": "5 units damaged in transit"
                }
            }
        ]
    },

    # order 555 from pasig, this covers the part quezon city couldn't fill
    {
        "_id": "7777777abc778",
        "sellerId": "4444444abc444",
        "orderId": "5555555abc555",
        "status": "received",
        "scheduledDate": datetime(2026, 11, 5, 9, 0, 0),
        "shippedAt": datetime(2026, 11, 5, 7, 0, 0),
        "receivedAt": datetime(2026, 11, 5, 11, 40, 0),
        "items": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc223",
                "quantity": 60,
                "receivedQty": 60
            }
        ]
    },

    # order 556 from quezon city, scheduled date already passed but not shipped yet so it's delayed
    {
        "_id": "7777777abc779",
        "sellerId": "4444444abc444",
        "orderId": "5555555abc556",
        "status": "scheduled",
        "scheduledDate": datetime(2026, 11, 25, 9, 0, 0),
        "shippedAt": None,
        "receivedAt": None,
        "items": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc222",
                "quantity": 260
            },
            {
                "productId": "1111111abc114",
                "warehouseId": "2222222abc222",
                "quantity": 200
            }
        ]
    },

    # order 558 from pasig, received in full
    {
        "_id": "7777777abc780",
        "sellerId": "4444444abc445",
        "orderId": "5555555abc558",
        "status": "received",
        "scheduledDate": datetime(2026, 11, 9, 10, 0, 0),
        "shippedAt": datetime(2026, 11, 9, 8, 0, 0),
        "receivedAt": datetime(2026, 11, 9, 12, 30, 0),
        "items": [
            {
                "productId": "1111111abc112",
                "warehouseId": "2222222abc223",
                "quantity": 300,
                "receivedQty": 300
            },
            {
                "productId": "1111111abc113",
                "warehouseId": "2222222abc223",
                "quantity": 150,
                "receivedQty": 150
            }
        ]
    },

    # order 559 from pasig, in transit and scheduled in the future so not delayed
    {
        "_id": "7777777abc781",
        "sellerId": "4444444abc445",
        "orderId": "5555555abc559",
        "status": "in transit",
        "scheduledDate": datetime(2026, 11, 30, 10, 0, 0),
        "shippedAt": datetime(2026, 11, 27, 8, 0, 0),
        "receivedAt": None,
        "items": [
            {
                "productId": "1111111abc114",
                "warehouseId": "2222222abc223",
                "quantity": 150
            },
            {
                "productId": "1111111abc115",
                "warehouseId": "2222222abc223",
                "quantity": 80
            }
        ]
    },

    # order 560 from makati, received in full
    {
        "_id": "7777777abc782",
        "sellerId": "4444444abc446",
        "orderId": "5555555abc560",
        "status": "received",
        "scheduledDate": datetime(2026, 11, 13, 9, 0, 0),
        "shippedAt": datetime(2026, 11, 13, 7, 0, 0),
        "receivedAt": datetime(2026, 11, 13, 10, 45, 0),
        "items": [
            {
                "productId": "1111111abc111",
                "warehouseId": "2222222abc224",
                "quantity": 200,
                "receivedQty": 200
            },
            {
                "productId": "1111111abc113",
                "warehouseId": "2222222abc224",
                "quantity": 100,
                "receivedQty": 100
            }
        ]
    }
])


# -------------------
# sales reports
# expected results for pipeline 5 (oversupplied if remaining >= 50% of received, undersupplied if <= 10%):
# 7-eleven, oreo strawberry: 20 left out of 360 received, undersupplied
# 7-eleven, oreo original: 245 left out of 395 received, oversupplied
# puregold, oreo original: 60 left out of 300 received, balanced
# puregold, toblerone: 10 left out of 150 received, undersupplied
# alfamart, oreo strawberry: 80 left out of 200 received, balanced
# alfamart, toblerone: 70 left out of 100 received, oversupplied
# -------------------
db["salesReports"].insert_many([
    # older 7-eleven report outside the 30 day window, to show the date filter works
    {
        "_id": "8888888abc887",
        "sellerId": "4444444abc444",
        "salesPeriod": {
            "startDate": datetime(2026, 9, 28),
            "endDate": datetime(2026, 10, 11)
        },
        "submittedAt": datetime(2026, 10, 12, 10, 0, 0),
        "items": [
            {
                "productId": "1111111abc111",
                "unitsSold": 280,
                "remainingStock": 30
            },
            {
                "productId": "1111111abc112",
                "unitsSold": 200,
                "remainingStock": 90
            }
        ]
    },

    # 7-eleven latest report
    {
        "_id": "8888888abc888",
        "sellerId": "4444444abc444",
        "salesPeriod": {
            "startDate": datetime(2026, 11, 5),
            "endDate": datetime(2026, 11, 18)
        },
        "submittedAt": datetime(2026, 11, 19, 10, 0, 0),
        "items": [
            {
                "productId": "1111111abc111",
                "unitsSold": 340,
                "remainingStock": 20
            },
            {
                "productId": "1111111abc112",
                "unitsSold": 150,
                "remainingStock": 245
            }
        ]
    },

    # puregold latest report
    {
        "_id": "8888888abc889",
        "sellerId": "4444444abc445",
        "salesPeriod": {
            "startDate": datetime(2026, 11, 9),
            "endDate": datetime(2026, 11, 22)
        },
        "submittedAt": datetime(2026, 11, 23, 9, 30, 0),
        "items": [
            {
                "productId": "1111111abc112",
                "unitsSold": 240,
                "remainingStock": 60
            },
            {
                "productId": "1111111abc113",
                "unitsSold": 140,
                "remainingStock": 10
            }
        ]
    },

    # alfamart latest report
    {
        "_id": "8888888abc890",
        "sellerId": "4444444abc446",
        "salesPeriod": {
            "startDate": datetime(2026, 11, 13),
            "endDate": datetime(2026, 11, 26)
        },
        "submittedAt": datetime(2026, 11, 26, 18, 0, 0),
        "items": [
            {
                "productId": "1111111abc111",
                "unitsSold": 120,
                "remainingStock": 80
            },
            {
                "productId": "1111111abc113",
                "unitsSold": 30,
                "remainingStock": 70
            }
        ]
    }
])

# -------------------
# check how many documents got inserted
# -------------------
for name in collectionNames:
    print(name + ": " + str(db[name].count_documents({})) + " documents")