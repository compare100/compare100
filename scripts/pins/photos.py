"""Local stock photos for Pinterest pins. Never hotlinked."""
from __future__ import annotations

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PHOTO_DIR = os.path.join(ROOT, "src", "static", "pins", "photos")

SLUG_CATEGORY = {
    "admiral-car-insurance-review": "car",
    "admiral-home-insurance-review": "home",
    "aldermore-savings-account": "savings",
    "amazon-appliances": "kitchen",
    "amazon-childrens-fashion": "kids_fashion",
    "amazon-computers": "computer",
    "amazon-fitness-wearables": "fitness",
    "amazon-floorcare": "vacuum",
    "amazon-furniture": "furniture",
    "amazon-gaming-and-accessories": "gaming",
    "amazon-groceries": "groceries",
    "amazon-health-and-beauty": "beauty",
    "amazon-mens-fashion": "mens_fashion",
    "amazon-smart-things": "smart",
    "amazon-televisions": "tv",
    "amazon-womens-fashion": "fashion",
    "autodoc-vehicle-parts": "parts",
    "backpackers-com-hostels": "hostel",
    "breeze-esim-review": "phone",
    "brittany-ferries-ferry-tickets": "ferry",
    "buy-car-parts-vehicle-parts": "parts",
    "carphone-warehouse-new-phone-contract-deals": "phone",
    "carphone-warehouse-phones": "phone",
    "carphone-warehouse-sim-only": "phone",
    "category/insurance/uk-travel-insurance-providers": "beach",
    "catered-ski-chalets-hostels": "ski",
    "compare-uk-mobile-deals": "phone",
    "compare-uk-travel-deals": "beach",
    "coverwise-travel-insurance": "beach",
    "cynergy-bank-savings-account": "savings",
    "game-over-bean-bags": "furniture",
    "gusto-camp-campsites-and-resorts": "camp",
    "hey-broadband": "broadband",
    "home-emergency-assist-plumbing-insurance": "plumbing",
    "hostelling-international-hostels": "hostel",
    "hostelworld-hostels": "hostel",
    "hotelplanner-hotels": "hotel",
    "laterooms-hotel-deals": "hotel",
    "lg-uk-televisions": "tv",
    "luxury-escapes-exclusive-hotel-deals": "hotel",
    "mymoneycomparison-breakdown-insurance-review": "car",
    "online-car-parts-uk-vehicle-parts": "parts",
    "park-and-go-airport-parking": "airport",
    "purple-parking-airport-parking": "airport",
    "saga-travel-insurance-review": "beach",
    "samboat-boat-rental": "boat",
    "secret-flight-club-cheap-flights": "flight",
    "smart-cover-plumbing-insurance": "plumbing",
    "st-christophers-inns-hostels": "hostel",
    "trainline-train-tickets": "train",
    "trip-com-global-hotel-deals": "hotel",
    "tyres-net": "tyres",
    "uk-personal-loan-calculator": "savings",
    "voyager-travel-insurance-review": "beach",
}


def photo_path(slug: str, variant: int) -> str:
    category = SLUG_CATEGORY.get(slug)
    if not category:
        raise SystemExit(f"ERROR   no photo category for {slug}")
    index = (variant % 3) + 1
    path = os.path.join(PHOTO_DIR, f"{category}-{index}.jpg")
    if not os.path.isfile(path):
        raise SystemExit(f"ERROR   missing pin photo {path}")
    return path
