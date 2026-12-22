"""Settings for the synthetic demo data.

Every number here is an illustrative assumption for a demo. None of it is a
real marketplace's fee, commission or policy.
"""

from datetime import date

SEED = 42
LABEL = "SYNTHETIC DEMO DATA"

START = date(2025, 6, 1)
END = date(2026, 11, 30)

PRODUCTS = 100
VARIANTS_PER_PRODUCT = 3
CUSTOMERS = 1000
ORDERS = 5000

LOCATION = "own_warehouse"

# Consumer marketplaces: share of customers, average discount, chance of
# return-to-origin (RTO), how much more often things are returned there,
# commission percent, forward shipping (rupees) and fixed fee per item.
MARKETPLACES = {
    "amazon": dict(share=0.24, discount=0.22, rto=0.03, returns=1.0,
                   commission=0.15, shipping=70, fixed_fee=15),
    "flipkart": dict(share=0.24, discount=0.27, rto=0.04, returns=1.0,
                     commission=0.14, shipping=65, fixed_fee=12),
    "meesho": dict(share=0.24, discount=0.35, rto=0.09, returns=1.15,
                   commission=0.0, shipping=60, fixed_fee=0),
    "myntra": dict(share=0.28, discount=0.30, rto=0.03, returns=1.35,
                   commission=0.22, shipping=75, fixed_fee=20),
}

# Blinkit and Zepto buy stock from the brand with purchase orders.
PURCHASE_ORDER_PLATFORMS = {
    "blinkit": dict(every_days=12, price_share_of_mrp=0.58),
    "zepto": dict(every_days=14, price_share_of_mrp=0.56),
}

CANCEL_RATE = 0.06
RETURN_SHIPPING = 80
TCS_PERCENT = 1.0
ADVERTISING_PER_MONTH = {"amazon": 9000, "flipkart": 7500, "meesho": 4000, "myntra": 11000}

# Sale periods, with how much bigger the discount and the demand get.
SALES = [
    (date(2025, 6, 20), date(2025, 7, 5), 1.25, 1.4),   # end-of-season sale
    (date(2025, 9, 23), date(2025, 10, 10), 1.35, 2.2), # festive sale
    (date(2025, 12, 20), date(2026, 1, 5), 1.2, 1.3),
    (date(2026, 6, 20), date(2026, 7, 5), 1.25, 1.4),
    (date(2026, 9, 22), date(2026, 10, 9), 1.35, 2.2),
]

# name, code, gender, sizes, MRP range, cost as share of MRP,
# base return rate, demand by month (Jan..Dec)
FLAT = [1.0] * 12
FESTIVE = [0.9, 0.8, 0.8, 0.8, 0.8, 0.9, 0.9, 1.0, 1.3, 1.8, 1.6, 1.1]
WINTER = [1.8, 1.2, 0.6, 0.3, 0.2, 0.2, 0.2, 0.3, 0.6, 1.2, 2.0, 2.3]
SUMMER = [0.7, 0.8, 1.2, 1.4, 1.5, 1.3, 1.1, 1.0, 0.9, 0.8, 0.7, 0.7]

CATEGORIES = [
    ("T-Shirts", "TSH", "men", ["S", "M", "L", "XL"], (499, 999), 0.32, 0.09, SUMMER),
    ("Shirts", "SHT", "men", ["S", "M", "L", "XL"], (899, 1799), 0.34, 0.12, FLAT),
    ("Jeans", "JNS", "men", ["30", "32", "34", "36"], (1199, 2499), 0.36, 0.18, FLAT),
    ("Kurtas", "KRT", "women", ["S", "M", "L", "XL"], (799, 1999), 0.33, 0.15, FESTIVE),
    ("Dresses", "DRS", "women", ["XS", "S", "M", "L"], (999, 2799), 0.35, 0.24, SUMMER),
    ("Ethnic Sets", "ETH", "women", ["S", "M", "L", "XL"], (1999, 4499), 0.38, 0.17, FESTIVE),
    ("Hoodies", "HOD", "unisex", ["S", "M", "L", "XL"], (1199, 2299), 0.37, 0.11, WINTER),
    ("Jackets", "JKT", "unisex", ["S", "M", "L", "XL"], (2299, 5999), 0.40, 0.13, WINTER),
    ("Track Pants", "TRK", "unisex", ["S", "M", "L", "XL"], (699, 1299), 0.33, 0.08, FLAT),
    ("Kids Sets", "KID", "boys", ["2-3Y", "4-5Y", "6-7Y", "8-9Y"], (599, 1199), 0.34, 0.10, FESTIVE),
]

COLOURS = ["Black", "Navy", "White", "Olive", "Maroon", "Mustard", "Teal",
           "Grey", "Beige", "Rust", "Sky Blue", "Bottle Green"]
FITS = ["Classic", "Slim Fit", "Relaxed", "Everyday", "Premium", "Essential", "Urban", "Heritage"]
FABRICS = ["Cotton", "Linen Blend", "Denim", "Rayon", "Fleece", "Khadi", "Modal", "Twill"]

# city, state, first digits of the PIN code
CITIES = [
    ("Jaipur", "Rajasthan", "302"), ("Udaipur", "Rajasthan", "313"),
    ("Delhi", "Delhi", "110"), ("Mumbai", "Maharashtra", "400"),
    ("Pune", "Maharashtra", "411"), ("Bengaluru", "Karnataka", "560"),
    ("Hyderabad", "Telangana", "500"), ("Chennai", "Tamil Nadu", "600"),
    ("Kolkata", "West Bengal", "700"), ("Ahmedabad", "Gujarat", "380"),
    ("Lucknow", "Uttar Pradesh", "226"), ("Indore", "Madhya Pradesh", "452"),
    ("Patna", "Bihar", "800"), ("Bhubaneswar", "Odisha", "751"),
    ("Kochi", "Kerala", "682"), ("Chandigarh", "Chandigarh", "160"),
]
