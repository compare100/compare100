"""Hand-written Pinterest hooks. At least four angles per allowlisted page."""

# Each angle: headline, subline, stat (shown large on the pin), description.
# Amazon angles carry no prices. No em dashes. No retailer name beside a price.

HOOKS = {
    "admiral-car-insurance-review": [
        {"headline": "Car insurance: check the cancellation fee before you renew", "subline": "£25 within 14 days, £60 after that", "stat": "£60", "description": "See what it costs to cancel a car policy, and how the cover tiers differ. Checked 20 December 2026."},
        {"headline": "Renewing car cover? Read the fees before you stay put", "subline": "Cancellation, courtesy car and windscreen rules on one page", "stat": "Fees", "description": "A plain guide to car insurance fees and cover levels, with the date the figures were checked."},
        {"headline": "What a £60 cancellation fee means at renewal", "subline": "The after-14-days charge, plus the cover that comes as standard", "stat": "£60", "description": "The page sets out the cancellation charge and what comprehensive cover includes."},
        {"headline": "Car insurance cover levels, side by side", "subline": "Windscreen, courtesy car and European cover compared", "stat": "Cover", "description": "Compare the main car insurance tiers and the extras that change the real cost."},
    ],
    "admiral-home-insurance-review": [
        {"headline": "Home insurance: contents limits worth checking", "subline": "Contents cover from £100,000 to £150,000 across three tiers", "stat": "£2,000", "description": "See the contents limits and the £2,000 single-item rule before you buy home cover."},
        {"headline": "Buildings and contents: what the policy actually covers", "subline": "Unlimited rebuild cost on all three tiers", "stat": "Home", "description": "A dated guide to buildings cover, contents limits and the single-item rule."},
        {"headline": "The £2,000 single-item rule on home contents", "subline": "Anything above that has to be listed on the policy", "stat": "£2,000", "description": "Check the single-item limit and the contents sums before you choose a home policy."},
        {"headline": "Home cover checked: limits, extras and gaps", "subline": "Accidental damage is optional on the entry tier", "stat": "Limits", "description": "Read the home insurance limits and which extras are included or optional."},
    ],
    "aldermore-savings-account": [
        {"headline": "Savings rates checked this week", "subline": "Best advertised fixed rate 5.16% AER on a 3-year bond", "stat": "5.16%", "description": "Compare the fixed bonds, cash ISAs and notice accounts, with rates checked 23 December 2026."},
        {"headline": "Fixed savings at 5.16% AER: see the full ladder", "subline": "Terms from nine months to five years, £1,000 minimum", "stat": "5.16%", "description": "The 3-year bond pays 5.16% AER. The page lists every other term beside it."},
        {"headline": "Cash ISA at 5.15% AER, tax-free", "subline": "The 3-year fixed ISA, with the other ISA terms listed", "stat": "5.15%", "description": "See the fixed cash ISA rates and the £1,000 minimum in one place."},
        {"headline": "Where a 3-year bond beats the 5-year rate", "subline": "5.16% AER against 5.06% on the longer tie-in", "stat": "5.16%", "description": "The advertised bond rates do not rise just because you lock the money away for longer."},
    ],
    "amazon-appliances": [
        {"headline": "Amazon appliances: what the listing leaves out", "subline": "Seller fees, delivery and who you are buying from", "stat": "Fees", "description": "A plain guide to buying appliances on Amazon, including seller fees and delivery."},
        {"headline": "Fridge and washer buys: check the seller rules", "subline": "Who fulfils the order and what the guarantee covers", "stat": "Buy", "description": "See how appliance listings work, who the seller is, and what to check before you order."},
        {"headline": "Large appliance delivery: what arrives at the door", "subline": "Installation, removal and returns on bulky goods", "stat": "Door", "description": "Delivery and returns on large appliances are not the same as a small parcel."},
        {"headline": "Appliance shopping: guarantee and returns in one place", "subline": "What Amazon covers, and what sits with the maker", "stat": "Cover", "description": "Read the guarantee, returns window and seller checks before you buy an appliance."},
    ],
    "amazon-childrens-fashion": [
        {"headline": "Kids clothes on Amazon: sizes, returns and delivery", "subline": "What free delivery needs, and how returns work", "stat": "Kids", "description": "A practical guide to children's fashion on Amazon, including delivery and returns."},
        {"headline": "Children's fashion: check the size guide first", "subline": "School clothes, shoes and the returns window", "stat": "Size", "description": "See how children's clothing listings, delivery and returns work before you order."},
        {"headline": "School-run clothes, without the guesswork", "subline": "Budget rails, Prime delivery and who ships the order", "stat": "Shop", "description": "Compare the ways to buy children's clothes on Amazon and what each delivery option needs."},
        {"headline": "Amazon kidswear: returns if the fit is wrong", "subline": "The returns window and what has to come back unused", "stat": "Fit", "description": "Read the returns rules for children's fashion before the parcel is opened."},
    ],
    "amazon-computers": [
        {"headline": "Amazon computers: new or Renewed, what you get", "subline": "The one-year Renewed guarantee, and what a new machine includes", "stat": "PC", "description": "See what Amazon Renewed means for a computer, including the guarantee and battery rule."},
        {"headline": "Renewed laptops: the guarantee that comes with them", "subline": "One year of cover from Amazon on Renewed computers", "stat": "1 year", "description": "A Renewed computer includes a one-year guarantee. A new machine relies on the maker's cover."},
        {"headline": "Buying a computer: VAT, seller and warranty", "subline": "Who you pay, and who stands behind the machine", "stat": "VAT", "description": "Read who sells the computer, how VAT is handled, and which warranty applies."},
        {"headline": "Amazon Renewed computers, checked", "subline": "Battery capacity, cosmetic grade and who may sell them", "stat": "Grade", "description": "The Renewed rules cover battery health, cosmetic condition and seller standards."},
    ],
    "amazon-fitness-wearables": [
        {"headline": "Fitness trackers: what the sensor is allowed to claim", "subline": "Heart-rate features are not sold as medical devices", "stat": "Watch", "description": "See what a fitness wearable can claim, and what the Renewed guarantee covers."},
        {"headline": "Wearables on Amazon: guarantee and returns", "subline": "Renewed cover lasts a year, with watches treated differently", "stat": "Band", "description": "Check the guarantee on a fitness tracker before you buy, including the watch exclusion."},
        {"headline": "A fitness watch is not a medical device", "subline": "UK rules on heart-rate claims, in plain English", "stat": "Claim", "description": "Fitness heart-rate monitoring is not a medical purpose. The page sets out the rule."},
        {"headline": "Amazon wearables: fees, cover and sensor claims", "subline": "What the listing should tell you before you buy", "stat": "Sensor", "description": "Read the seller fees, the guarantee and the limits on health claims."},
    ],
    "amazon-floorcare": [
        {"headline": "Amazon vacuums: anyone can list one", "subline": "Home and kitchen is an open category, so check the seller", "stat": "Vac", "description": "See who can sell a vacuum on Amazon and what to check before you buy."},
        {"headline": "Floorcare buys: check the seller, not just the stars", "subline": "Open listings, gated categories and brand controls", "stat": "Seller", "description": "A vacuum listing can come from any seller. The page explains the category rules."},
        {"headline": "Buying a vacuum: invoice rules and open listings", "subline": "When a seller needs paperwork, and when they do not", "stat": "List", "description": "Some categories need invoices. Floorcare often does not. Read the difference first."},
        {"headline": "Amazon floorcare, without the guesswork", "subline": "Who you pay, and what the monthly seller plan means", "stat": "Clean", "description": "A short guide to vacuum listings, sellers and the checks worth making."},
    ],
    "amazon-furniture": [
        {"headline": "Amazon furniture: returns on a large item", "subline": "30 days to start a return, then the courier window", "stat": "Sofa", "description": "See the furniture returns window and how bulky delivery works."},
        {"headline": "Sofa and table delivery: room of choice or doorstep", "subline": "Scheduled delivery and the heavy-item rules", "stat": "Room", "description": "Large furniture may stop at the entrance unless you book the right delivery."},
        {"headline": "Furniture returns: the 30-day window", "subline": "Start the return in time, and keep the unused condition", "stat": "30 days", "description": "You have 30 days to start a furniture return. The page sets out the courier timing."},
        {"headline": "Buying furniture on Amazon, checked", "subline": "Bulky fees, room delivery and the A-to-z claim window", "stat": "Home", "description": "Read the delivery, returns and marketplace cover before a large furniture order."},
    ],
    "amazon-gaming-and-accessories": [
        {"headline": "Amazon gaming: consoles, games and what is included", "subline": "Cloud gaming, boxed games and the age-rating rules", "stat": "Play", "description": "A guide to buying games and accessories on Amazon, including Luna and PEGI ratings."},
        {"headline": "Cloud gaming or a boxed copy: pick the right buy", "subline": "What a Prime month includes, and what still ships", "stat": "Game", "description": "See the difference between a download, a disc and cloud gaming before you buy."},
        {"headline": "PEGI ratings are the law on game sales", "subline": "12, 16 and 18 ratings, and why the till has to check", "stat": "PEGI", "description": "UK game sales have to follow PEGI ratings. The page sets out the rule."},
        {"headline": "Gaming accessories: check the listing first", "subline": "Console fees, game fees and what the seller keeps", "stat": "Pad", "description": "Read how Amazon treats games, consoles and accessories before you order."},
    ],
    "amazon-groceries": [
        {"headline": "Amazon groceries: delivery windows and date codes", "subline": "Who picks the order, and how fresh-food refunds work", "stat": "Food", "description": "See grocery delivery options, date codes and refunds for damaged fresh food."},
        {"headline": "Same-day groceries: who you are buying from", "subline": "Amazon Fresh and the supermarket partners on one page", "stat": "Fresh", "description": "Grocery orders can come from Amazon or a partner supermarket. Check which one."},
        {"headline": "Fresh food refunds: 7 days to report a problem", "subline": "No return needed for a spilled or damaged item", "stat": "7 days", "description": "Damaged fresh items can be reported within 7 days, with no return required."},
        {"headline": "Grocery delivery, checked before you fill a basket", "subline": "One-hour slots, date codes and who supplies the food", "stat": "Slot", "description": "Read the delivery windows and supplier names before you place a grocery order."},
    ],
    "amazon-health-and-beauty": [
        {"headline": "Beauty buys: the hygiene seal rule on returns", "subline": "Opened cosmetics cannot go back once the seal is broken", "stat": "Seal", "description": "See the beauty returns rule, the 30-day window on sealed items, and return postage."},
        {"headline": "Opened skincare cannot be returned", "subline": "The hygiene seal decides whether a return is allowed", "stat": "Open", "description": "Once the hygiene seal is broken, opened beauty products are excluded from return."},
        {"headline": "Amazon beauty: 30 days on sealed items", "subline": "The voluntary window sits on top of the 14-day right", "stat": "30 days", "description": "Sealed beauty items can be returned within 30 days. Opened items follow the seal rule."},
        {"headline": "Health and beauty shopping, checked", "subline": "Returns, seller fees and what the listing should show", "stat": "Care", "description": "Read the returns, postage and seller rules before you buy beauty products."},
    ],
    "amazon-mens-fashion": [
        {"headline": "Men's fashion: free returns if the fit is wrong", "subline": "Clothes marked Free Return, and the 30-day window", "stat": "Fit", "description": "See when a men's clothing return is free, and what the listing has to say."},
        {"headline": "Clothes that do not fit: send them back unworn", "subline": "Tags on, unused, within 30 days of delivery", "stat": "Return", "description": "Fashion returns need the item unworn, with tags, inside the 30-day window."},
        {"headline": "Fibre labels are required on UK clothing", "subline": "The fabric mix has to be printed in English", "stat": "Label", "description": "UK rules require a durable fibre label. Check it before you keep the garment."},
        {"headline": "Amazon menswear: returns, labels and sellers", "subline": "Who you buy from, and what a free return needs", "stat": "Shirt", "description": "A short guide to men's fashion listings, fibre labels and returns."},
    ],
    "amazon-smart-things": [
        {"headline": "Smart home kit: four years of security updates", "subline": "The minimum update period, and the published end dates", "stat": "4 years", "description": "New smart home devices sold on Amazon carry at least four years of security updates."},
        {"headline": "Echo and Ring: when the updates stop", "subline": "Published end dates, not a vague promise", "stat": "Update", "description": "See the security-update end dates for Echo and Ring devices before you buy."},
        {"headline": "A smart camera should not ship with a default password", "subline": "UK rules on passwords, contacts and update periods", "stat": "Secure", "description": "Connectable products have to meet UK security rules. The page lists what that means."},
        {"headline": "Amazon smart home, checked", "subline": "Update periods, Ring dates and the statement of compliance", "stat": "Home", "description": "Read the update promises and compliance notes before you add a smart device."},
    ],
    "amazon-televisions": [
        {"headline": "Amazon Fire TV: guarantee, power and parts", "subline": "One year on the set, 90 days on a spare remote", "stat": "TV", "description": "See the Fire TV guarantee, published power figures and who stands behind the set."},
        {"headline": "Fire TV sets: what the one-year guarantee covers", "subline": "Amazon-built sets only, not every brand on the shelf", "stat": "1 year", "description": "Amazon-built Fire TVs include a one-year guarantee. Other brands use their own cover."},
        {"headline": "TV power figures, published on the compliance sheet", "subline": "On-mode watts by screen size, from Amazon's own sheet", "stat": "Watts", "description": "The Fire TV sheets publish on-mode power by size. Check them before you buy."},
        {"headline": "Buying a television: guarantee and energy notes", "subline": "What Amazon covers, and what the maker covers", "stat": "Screen", "description": "Read the guarantee split and the published energy notes on Fire TV sets."},
    ],
    "amazon-womens-fashion": [
        {"headline": "Women's fashion: free returns and pre-owned rails", "subline": "30-day fashion returns, plus two second-hand routes", "stat": "Dress", "description": "See free fashion returns and the pre-owned designer options on Amazon."},
        {"headline": "Pre-owned designer, inside the same shop", "subline": "Luxury Stores and Amazon Resale, side by side", "stat": "Pre-owned", "description": "There are two ways to buy women's clothes second-hand on Amazon. The page explains both."},
        {"headline": "Fashion returns: 30 days, no minimum spend", "subline": "Clothes, shoes, bags, jewellery and watches", "stat": "30 days", "description": "Amazon's fashion returns window is 30 days, with no minimum purchase."},
        {"headline": "Amazon womenswear: resale grades explained", "subline": "Like New, Very Good, Good and Acceptable", "stat": "Grade", "description": "Amazon Resale grades tell you the condition before you buy a returned item."},
    ],
    "autodoc-vehicle-parts": [
        {"headline": "Car parts: check delivery before you order", "subline": "Standard delivery £8.45 below £130, then £1.90", "stat": "£8.45", "description": "See parts delivery charges, dispatch times and who you contract with."},
        {"headline": "Brake pads and delivery: the full parts cost", "subline": "A Fiesta pad set plus the under-£130 delivery charge", "stat": "Parts", "description": "The page works a delivered brake-pad example and the delivery bands."},
        {"headline": "Vehicle parts from a 7.8 million catalogue", "subline": "Dispatch in 1 to 2 working days after payment", "stat": "7.8m", "description": "Check the catalogue size, dispatch time and delivery charges before you order."},
        {"headline": "Who sells the part, and who ships it", "subline": "The Berlin seller, the UK company and the delivery rules", "stat": "Seller", "description": "Read the contracting party and the UK delivery terms on the parts page."},
    ],
    "backpackers-com-hostels": [
        {"headline": "Hostel stays: compare before you book", "subline": "Dorms, private rooms and the booking rules on one hub", "stat": "Hostel", "description": "Compare hostel options and the booking terms before you reserve a bed."},
        {"headline": "Budget beds: dorm or private room", "subline": "What hostel hubs list, and what to check at booking", "stat": "Bed", "description": "See how hostel listings work and which booking terms matter."},
        {"headline": "UK hostel search, without the guesswork", "subline": "Providers, room types and cancellation notes", "stat": "Stay", "description": "A short hub for hostel stays, with the providers and terms in one place."},
        {"headline": "Book a hostel with the rules in view", "subline": "Deposits, arrival times and what the listing includes", "stat": "Book", "description": "Read the hostel booking notes before you pay a deposit."},
    ],
    "breeze-esim-review": [
        {"headline": "Travel eSIM: data plans you can set up in minutes", "subline": "Fixed plans from 1GB to 100GB, plus day passes", "stat": "eSIM", "description": "See Breeze eSIM coverage, plan sizes and who operates the service."},
        {"headline": "190+ countries on one travel eSIM", "subline": "1,200+ networks, with fixed and unlimited plans", "stat": "190+", "description": "The review covers country reach, plan sizes and the companies behind the eSIM."},
        {"headline": "Short trip or heavy use: pick the data plan", "subline": "1GB to 100GB fixed plans, plus 24-hour day plans", "stat": "Data", "description": "Match the eSIM plan to the trip length before you install it."},
        {"headline": "eSIM setup before you fly", "subline": "Coverage, plan sizes and the UK companies involved", "stat": "Travel", "description": "Read the coverage claim and plan range, checked 6 September 2026."},
    ],
    "brittany-ferries-ferry-tickets": [
        {"headline": "UK to France ferries: fares and the fare types", "subline": "Portsmouth to Santander from £265, or £314 with a cabin", "stat": "£265", "description": "See example ferry fares, cabin prices and the Early Bird, Standard and Flexi rules."},
        {"headline": "Ferry tickets: Early Bird, Standard or Flexi", "subline": "Flexi allows free changes up to four hours before sailing", "stat": "Flexi", "description": "Compare the three fare types and what each one lets you change."},
        {"headline": "A cabin on the Santander sailing from £314", "subline": "Inside 4-berth cabin price, beside the £265 seat fare", "stat": "£314", "description": "The page lists the seat fare and the cabin fare for Portsmouth to Santander."},
        {"headline": "12 ships, 14 routes: check the ferry rules", "subline": "UK, France, Spain and Ireland ports on one page", "stat": "14", "description": "Read the network, example fares and change rules before you book a ferry."},
    ],
    "buy-car-parts-vehicle-parts": [
        {"headline": "Car parts: who you actually buy from", "subline": "The Berlin seller, and no UK company named on the site", "stat": "Parts", "description": "See who sells the parts, the delivery charge and the catalogue claim."},
        {"headline": "Parts delivery £8.45: check the basket first", "subline": "Standard delivery and the 20% VAT already in the price", "stat": "£8.45", "description": "Delivery is £8.45 on smaller orders. The page sets out the bands."},
        {"headline": "Over 5 million car parts, one checkout", "subline": "Catalogue size, seller identity and delivery", "stat": "5m", "description": "Read the range claim and the seller details before you order parts."},
        {"headline": "Vehicle parts: seller, VAT and delivery", "subline": "What the site publishes, and what it leaves unnamed", "stat": "VAT", "description": "A plain check of the parts seller, VAT and delivery terms."},
    ],
    "carphone-warehouse-new-phone-contract-deals": [
        {"headline": "New phone contracts: the real 24-month cost", "subline": "From £11.99 a month, rising after the April increase", "stat": "£11.99", "description": "See the starting monthly price and the later April increase on a 24-month phone deal."},
        {"headline": "Pay monthly phones from £11.99 a month", "subline": "£5 up front on the cheapest listed deal", "stat": "£11.99", "description": "The cheapest listed pay-monthly deal starts at £11.99 a month plus £5 up front."},
        {"headline": "That £11.99 deal becomes £15.59 later", "subline": "Two April increases change the 24-month cost", "stat": "£15.59", "description": "The page shows the starting price and the price after the published April rises."},
        {"headline": "Phone contracts: 131 deals, one cost check", "subline": "Handset deals listed, with the April price rises", "stat": "131", "description": "Compare the listed handset deals and the mid-contract price increases."},
    ],
    "carphone-warehouse-phones": [
        {"headline": "Pay monthly handsets from £14.99 a month", "subline": "Vodafone and iD Mobile deals, with free delivery", "stat": "£14.99", "description": "See the starting handset price, SIM-only from £6, and which networks are sold."},
        {"headline": "SIM only from £6 a month, beside the phones", "subline": "72 plans over 1, 12 and 24 months", "stat": "£6", "description": "The phones page also lists SIM-only plans from £6 a month."},
        {"headline": "Handset deals: networks and free delivery", "subline": "110 Vodafone and 139 iD Mobile deals listed", "stat": "Deals", "description": "Check which networks are sold and how many handset deals are listed."},
        {"headline": "Phone shop check: deals, delivery and networks", "subline": "Who operates the shop, and what the listings show", "stat": "Phone", "description": "Read the operator, network list and starting prices before you buy a phone."},
    ],
    "carphone-warehouse-sim-only": [
        {"headline": "UK SIM-only deals from £6 a month", "subline": "25GB, unlimited minutes and texts, 1-month rolling", "stat": "£6", "description": "The cheapest listed SIM-only plan is £6 a month for 25GB. Checked 20 December 2026."},
        {"headline": "SIM-only from £6: 25GB on a rolling month", "subline": "£0 up front on every listed SIM-only plan", "stat": "£6", "description": "See the £6 plan, the £0 upfront cost, and the higher-data rolling deals."},
        {"headline": "120GB for £9, or unlimited data for £14", "subline": "1-month rolling high-data SIM plans", "stat": "£9", "description": "The page lists £9 for 120GB, £10 for 150GB and £14 for unlimited data."},
        {"headline": "15 SIM-only plans, checked this month", "subline": "Rolling and 24-month plans, with the later price rises", "stat": "15", "description": "Compare the 15 listed SIM-only plans and the published April increases."},
    ],
    "category/insurance/uk-travel-insurance-providers": [
        {"headline": "UK travel insurance from £3.60", "subline": "Four days in Europe, ages 20 to 40, checked 28 December", "stat": "£3.60", "description": "Single-trip Europe cover starts from £3.60. Annual cover starts from £10.95."},
        {"headline": "Europe trip cover from £3.60", "subline": "Five cover levels, compared on one hub", "stat": "£3.60", "description": "See the starting single-trip price and the five levels side by side."},
        {"headline": "Annual travel cover from £10.95", "subline": "Ages 26 to 30 on the hub's annual example", "stat": "£10.95", "description": "Annual multi-trip cover starts from £10.95 on the checked example."},
        {"headline": "Travel insurance providers, one comparison", "subline": "Medical limits, excess and the starting prices", "stat": "Cover", "description": "Compare UK travel insurance providers, prices and medical limits on one hub."},
    ],
    "catered-ski-chalets-hostels": [
        {"headline": "Catered ski weeks: compare the chalet stays", "subline": "Five chalets, four resorts, three countries", "stat": "Ski", "description": "See the chalet estate, resort list and what the published week prices include."},
        {"headline": "A catered ski week, with the small print", "subline": "Austria, France and Italy chalets on one page", "stat": "Week", "description": "Read the chalet list and the protection notes before you book a ski week."},
        {"headline": "Ski chalets: ATOL and ABTA checks", "subline": "Neither protection is held on the published terms", "stat": "Check", "description": "The page records that ATOL and ABTA are not held. Check that before you pay."},
        {"headline": "Catered chalets across three countries", "subline": "Gerlos to St Anton, with the estate listed", "stat": "Alps", "description": "Compare the catered ski chalets and the booking protections."},
    ],
    "compare-uk-mobile-deals": [
        {"headline": "UK SIM-only deals from £6 a month", "subline": "Pay monthly, SIM free and SIM only on one hub", "stat": "£6", "description": "Compare UK mobile deals, including SIM-only from £6 a month. Checked 20 December 2026."},
        {"headline": "Mobile deals: SIM only, pay monthly, SIM free", "subline": "The hub lists the current starting prices", "stat": "Mobile", "description": "See the mobile hub's starting prices and the deal types in one place."},
        {"headline": "Pay monthly phones and SIM-only, side by side", "subline": "Handset totals and monthly prices on one page", "stat": "Deals", "description": "The mobiles hub puts SIM-only and handset deals on the same page."},
        {"headline": "Compare UK mobile deals before you switch", "subline": "Checked 20 December 2026, with the live tables", "stat": "Switch", "description": "Read the mobile hub before you change network or buy a handset."},
    ],
    "compare-uk-travel-deals": [
        {"headline": "UK travel deals: insurance, stays and tickets", "subline": "Europe trip cover from £3.60 on the travel hub", "stat": "£3.60", "description": "The travel hub links insurance, hotels, ferries and tickets, with dated prices."},
        {"headline": "Travel insurance from £3.60, plus the rest of the trip", "subline": "Annual cover from £10.95 on the same hub", "stat": "£3.60", "description": "Start with the travel insurance prices, then the other travel comparisons."},
        {"headline": "Plan the trip: cover, rooms and crossings", "subline": "Travel comparisons gathered on one hub", "stat": "Trip", "description": "Use the travel hub to check insurance, hotels and ferry options."},
        {"headline": "Compare UK travel deals in one place", "subline": "Insurance, hotels, ferries and tickets", "stat": "Travel", "description": "A single hub for the travel comparisons, with the checked starting prices."},
    ],
    "coverwise-travel-insurance": [
        {"headline": "Travel insurance from £3.60, with £20m medical", "subline": "Five levels, Standard Plus to Platinum", "stat": "£3.60", "description": "Single-trip cover starts from £3.60. Emergency medical cover is £20,000,000 on every level."},
        {"headline": "£20,000,000 medical cover on all five levels", "subline": "Excess £100, £50 or nil, depending on the level", "stat": "£20m", "description": "Every Coverwise level includes £20,000,000 emergency medical cover."},
        {"headline": "Cancellation cover from £1,000 to £6,000", "subline": "Standard Plus to Platinum, on one page", "stat": "£6,000", "description": "Cancellation limits rise from £1,000 to £6,000 across the five levels."},
        {"headline": "Five travel cover levels, one medical limit", "subline": "Checked 20 December 2026", "stat": "5", "description": "Compare the five levels, the shared medical limit and the excess options."},
    ],
    "cynergy-bank-savings-account": [
        {"headline": "Savings rates checked: 5.36% on a one-year bond", "subline": "£1,000 minimum, with notice accounts and ISAs listed", "stat": "5.36%", "description": "The one-year fixed bond pays 5.36% AER. Easy access is closed to new savers."},
        {"headline": "One-year bond at 5.36% AER", "subline": "Longer advertised terms currently pay less", "stat": "5.36%", "description": "New savers get 5.36% AER on the one-year bond. The page lists every other term."},
        {"headline": "120-day notice savings at 4.18% AER", "subline": "The best notice rate without locking the money away", "stat": "4.18%", "description": "The 120-day notice account pays 4.18% AER, with a £500 minimum."},
        {"headline": "Online ISA at 4.15% AER, from £1", "subline": "Transfers in accepted, checked 21 December 2026", "stat": "4.15%", "description": "The Online ISA pays 4.15% AER variable and opens with £1."},
    ],
    "game-over-bean-bags": [
        {"headline": "Gaming bean bags from £39.99 delivered", "subline": "Mini gaming seat, free mainland UK delivery", "stat": "£39.99", "description": "The Mini Gaming Bean Bag is £39.99 delivered. The range runs to the lounger."},
        {"headline": "A gaming seat for £39.99, delivered", "subline": "51 x 47 x 46cm, checked 18 September 2026", "stat": "£39.99", "description": "See the Mini seat price, the Classic chair and the replacement bead packs."},
        {"headline": "Classic gaming chair at £74.99", "subline": "Against an £84.97 comparison price, L83cm", "stat": "£74.99", "description": "The Classic chair is listed at £74.99. The page shows the size and filling."},
        {"headline": "Bean bag range from £22.99 to £109.99", "subline": "28 products listed, with bead refills priced", "stat": "£22.99", "description": "Compare the gaming seat prices, sizes and replacement beads."},
    ],
    "gusto-camp-campsites-and-resorts": [
        {"headline": "Campsite stays: check the cancellation rule", "subline": "100% of the travel sum from 28 days before arrival", "stat": "Cancel", "description": "See the cancellation charge and which countries the campsite stays cover."},
        {"headline": "Italy and Austria campsite stays", "subline": "Mobile homes and safari tents on established sites", "stat": "Camp", "description": "The stays are in Italy and Austria only. Read the cancellation terms first."},
        {"headline": "Cancel inside 28 days and the stay is charged in full", "subline": "The published cancellation ladder", "stat": "28 days", "description": "From 28 days before arrival, cancellation costs 100% of the travel sum."},
        {"headline": "Campsite resorts, with the booking rules", "subline": "Operator details and the destinations listed", "stat": "Stay", "description": "Read the operator notes and cancellation terms before you book a campsite stay."},
    ],
    "hey-broadband": [
        {"headline": "Full fibre from £23 a month", "subline": "150Mbps symmetrical, 24-month term", "stat": "£23", "description": "The entry package is 150Mbps up and down at £23 a month. Checked 18 September 2026."},
        {"headline": "150Mbps broadband at £23 a month", "subline": "Rising to £27 by April 2028 on the published path", "stat": "£23", "description": "See the £23 start price and the later April rises on the 24-month term."},
        {"headline": "900Mbps symmetrical at £43 a month", "subline": "The top package on a 24-month term", "stat": "£43", "description": "The Gigafast package is 900Mbps symmetrical at £43 a month."},
        {"headline": "Broadband packages: 150Mbps to 900Mbps", "subline": "Monthly prices and the April increases", "stat": "Fibre", "description": "Compare the broadband packages, speeds and later price rises."},
    ],
    "home-emergency-assist-plumbing-insurance": [
        {"headline": "Home emergency cover from £9.78 a month", "subline": "Complete cover, £1,000 a claim, £3,000 a year", "stat": "£9.78", "description": "Complete home emergency cover is £9.78 a month, with the claim limits listed."},
        {"headline": "Plumbing emergency: £1,000 a claim", "subline": "£3,000 a year on the Complete plan", "stat": "£1,000", "description": "See the monthly price, claim limit and excess options for home emergency cover."},
        {"headline": "Excess choices: £0, £60 or £95", "subline": "Plus the compulsory £60 in the first 90 days", "stat": "Excess", "description": "You can choose the excess. A compulsory £60 also applies in the first 90 days."},
        {"headline": "Home emergency plans, checked", "subline": "Monthly prices, claim caps and waiting rules", "stat": "Home", "description": "Compare the home emergency plans and the limits that apply to a claim."},
    ],
    "hostelling-international-hostels": [
        {"headline": "Hostelling International: 2,300 hostels", "subline": "Membership, booking terms and what HI actually runs", "stat": "2,300", "description": "See the HI network size, membership and booking terms."},
        {"headline": "HI membership and hostel booking terms", "subline": "More than 2.63 million members worldwide", "stat": "HI", "description": "Read how HI membership and hostel bookings work before you stay."},
        {"headline": "Youth hostels: who runs the HI network", "subline": "The federation, the charity and the London office", "stat": "Network", "description": "The page names the legal entity and the size of the hostel network."},
        {"headline": "Book an HI hostel with the terms in view", "subline": "Membership, founding dates and booking notes", "stat": "Stay", "description": "Check the HI booking terms and membership notes before you travel."},
    ],
    "hostelworld-hostels": [
        {"headline": "Hostelworld: the deposit and the balance", "subline": "About 12% to 15% at booking, the rest at the door", "stat": "Deposit", "description": "See how the Hostelworld deposit works and what you pay when you arrive."},
        {"headline": "Around 17,000 hostels in 180+ countries", "subline": "Reviews only from guests who booked and stayed", "stat": "17,000", "description": "The review covers the listing size, the deposit and the review rules."},
        {"headline": "Pay a deposit now, the balance at the hostel", "subline": "Hostelworld's own guide puts the deposit at 12% to 15%", "stat": "15%", "description": "Most of the stay is paid at the property. The deposit is taken at booking."},
        {"headline": "Hostel booking: reviews and payment split", "subline": "13.7 million guest reviews from stayed bookings", "stat": "Reviews", "description": "Read the deposit rule and how Hostelworld reviews are collected."},
    ],
    "hotelplanner-hotels": [
        {"headline": "Group hotel rates: how the bidding works", "subline": "Nine rooms a night or more for the group guarantee", "stat": "Group", "description": "See how group hotel bidding works and when the rate guarantee applies."},
        {"headline": "Hotel group bookings from 9 rooms a night", "subline": "The published threshold for the group rate guarantee", "stat": "9", "description": "The group rate guarantee starts at 9 rooms per night."},
        {"headline": "Who you contract with on a group hotel stay", "subline": "The US booking company and the UK office", "stat": "Book", "description": "Read the contracting parties and the group booking rules."},
        {"headline": "HotelPlanner group rates, checked", "subline": "Bidding, referral fees and the room threshold", "stat": "Rates", "description": "A plain guide to group hotel rates and how the bidding process works."},
    ],
    "laterooms-hotel-deals": [
        {"headline": "Last-minute hotels: London from £34 a night", "subline": "UK lead-in from £18, checked 19 September 2026", "stat": "£34", "description": "LateRooms' own lead-in prices start from £18 in the UK and £34 in London."},
        {"headline": "UK hotel rooms from £18 a night", "subline": "England from £26, London from £34", "stat": "£18", "description": "See the published lead-in hotel prices by area."},
        {"headline": "London hotels from £34, City from £45", "subline": "Luxury London lead-in from £80", "stat": "£34", "description": "The page lists London, City of London and luxury London lead-in prices."},
        {"headline": "Last-minute hotel deals, prices checked", "subline": "Who supplies the rooms, and how you pay", "stat": "Hotel", "description": "Read the lead-in prices and whether you pay now or at the hotel."},
    ],
    "lg-uk-televisions": [
        {"headline": "LG TVs: warranty and the collection fee", "subline": "12 months parts and labour, £49.99 collection on some returns", "stat": "£49.99", "description": "See the TV warranty and the £49.99 collection fee on unwanted sets over 32 inches."},
        {"headline": "12-month TV warranty, parts and labour", "subline": "5-year panel-only cover on selected OLED ranges", "stat": "12 months", "description": "Standard TV cover is 12 months. Some OLED panels have longer panel-only cover."},
        {"headline": "Returning a TV: the £49.99 collection fee", "subline": "Listed for unwanted sets over 32 inches", "stat": "£49.99", "description": "The standard terms list a £49.99 collection fee on larger unwanted TVs."},
        {"headline": "LG televisions: warranty, returns and UK company", "subline": "14-day change-of-mind returns on the published terms", "stat": "TV", "description": "Read the warranty, returns window and UK company details."},
    ],
    "luxury-escapes-exclusive-hotel-deals": [
        {"headline": "Member hotel stays from £219 for two nights", "subline": "Member and non-member prices shown side by side", "stat": "£219", "description": "The cheapest offers seen were £219 for two nights. Member savings are listed per stay."},
        {"headline": "Member savings of £20 to £70 a stay", "subline": "The gap on the nine offers that were read", "stat": "£70", "description": "Published member savings ran from £20 to £70 across the offers checked."},
        {"headline": "Two nights from £219, member price", "subline": "Edinburgh and Porto offers on the checked list", "stat": "£219", "description": "See the cheapest two-night offers and the member saving on each stay."},
        {"headline": "Hotel escapes: member price beside the public price", "subline": "Checked 8 October 2026", "stat": "Member", "description": "Every offer shows the member price next to the non-member price."},
    ],
    "mymoneycomparison-breakdown-insurance-review": [
        {"headline": "Breakdown cover: up to 10 quotes from one form", "subline": "A comparison service, not an insurer", "stat": "10", "description": "One form can return quotes from up to 10 UK breakdown providers."},
        {"headline": "Compare breakdown quotes in one go", "subline": "The firm introduces you, it does not insure you", "stat": "Quote", "description": "MyMoneyComparison is a quote service. The page names the company and FCA reference."},
        {"headline": "Breakdown insurance quotes from £15.49", "subline": "Example prices on the comparison page", "stat": "£15.49", "description": "See the example breakdown prices and how the quote panel works."},
        {"headline": "Breakdown comparison, checked", "subline": "Who runs the form, and who underwrites the quotes", "stat": "Cover", "description": "Read who operates the comparison and what the quote panel returns."},
    ],
    "online-car-parts-uk-vehicle-parts": [
        {"headline": "Car parts: same shop, different name", "subline": "Shared address and register number with Buy Car Parts", "stat": "Parts", "description": "The page shows the shared address, register number and seller behind the site."},
        {"headline": "Vehicle parts delivery from £8.45", "subline": "The under-£130 delivery charge, with VAT included", "stat": "£8.45", "description": "See the delivery charge and who actually sells the parts."},
        {"headline": "Who sells the parts on this site", "subline": "AUTODOC SE in Berlin, with no UK company named", "stat": "Seller", "description": "The contracting seller is in Berlin. No UK company is named."},
        {"headline": "Online car parts, seller checked", "subline": "Owner, seller and delivery on one page", "stat": "Check", "description": "Read the ownership, seller and delivery notes before you order."},
    ],
    "park-and-go-airport-parking": [
        {"headline": "Heathrow parking: eight days from £81", "subline": "Self-park, keep your keys, priced 8 October 2026", "stat": "£81", "description": "The cheapest Heathrow quote for eight days was £81, with no booking fee."},
        {"headline": "Airport parking: compare before you book", "subline": "Over 70 car parks at more than 20 UK airports", "stat": "Park", "description": "Compare airport parking quotes, including Heathrow and Manchester."},
        {"headline": "Manchester parking from £44.99", "subline": "Park and ride, the cheapest quote on the check", "stat": "£44.99", "description": "The cheapest overall quote was £44.99 for Manchester park and ride."},
        {"headline": "Heathrow meet and greet up to £148.99", "subline": "Same eight days, different car park and service", "stat": "£148.99", "description": "The dearest Heathrow quote for the same dates was £148.99."},
    ],
    "purple-parking-airport-parking": [
        {"headline": "Gatwick parking: compare before you book", "subline": "Park and ride from £4.21 a day, £33.75 for 8 days", "stat": "£4.21", "description": "Gatwick park and ride starts from £4.21 a day. Heathrow starts from £5.12 a day."},
        {"headline": "Gatwick park and ride from £4.21 a day", "subline": "£33.75 for an 8-day stay", "stat": "£4.21", "description": "See the Gatwick and Heathrow park-and-ride prices for a day and for 8 days."},
        {"headline": "Heathrow park and ride from £5.12 a day", "subline": "£40.95 for 8 days, checked 7 September 2026", "stat": "£5.12", "description": "Heathrow park and ride starts from £5.12 a day on the checked quote."},
        {"headline": "Park and ride or meet and greet", "subline": "Meet and greet from £5.87 a day at Gatwick", "stat": "£5.87", "description": "Compare park and ride with meet and greet at Gatwick and Heathrow."},
    ],
    "saga-travel-insurance-review": [
        {"headline": "Travel insurance from age 50, no upper limit", "subline": "Plus cover: £20,000,000 medical and £20,000 cancellation", "stat": "50+", "description": "Saga travel insurance starts at age 50, with no upper age limit."},
        {"headline": "£20,000,000 medical cover on Plus", "subline": "Cancellation up to £20,000, baggage up to £10,000", "stat": "£20m", "description": "The Plus level lists £20 million medical cover and £20,000 cancellation."},
        {"headline": "No upper age limit on this travel cover", "subline": "Minimum age 50, with no exceptions", "stat": "Age", "description": "The minimum age is 50. There is no published upper age limit."},
        {"headline": "Over-50s travel cover, limits checked", "subline": "Medical, cancellation and baggage on one page", "stat": "Cover", "description": "Read the age rule and the Plus cover limits before you buy."},
    ],
    "samboat-boat-rental": [
        {"headline": "Boat hire: 50,000 boats, and who carries the risk", "subline": "A French contract, with 161 boats listed in the UK", "stat": "50,000", "description": "See the fleet size, the French contract and the commission the owner pays."},
        {"headline": "Hire a yacht: the contract is French", "subline": "More than 50,000 boats and 1,400 destinations", "stat": "Hire", "description": "SamBoat lists more than 50,000 boats. The rental contract is under French law."},
        {"headline": "161 boats listed in the United Kingdom", "subline": "Part of a fleet of more than 50,000", "stat": "161", "description": "The UK listing count sits inside a much larger worldwide fleet."},
        {"headline": "Boat rental: commission and contract", "subline": "20% of the rental, cut to 10% on some extras", "stat": "20%", "description": "The owner pays 20% commission on the rental. Read the contract notes first."},
    ],
    "secret-flight-club-cheap-flights": [
        {"headline": "Flight club membership: £36 a year", "subline": "7-day trial, then automatic renewal", "stat": "£36", "description": "Membership is £36 a year after a 7-day trial. Renewal is automatic."},
        {"headline": "£36 a year after a 7-day trial", "subline": "Card required, with £36 pre-authorised", "stat": "£36", "description": "The trial needs a card. £36 is pre-authorised and held during the trial."},
        {"headline": "Flight deals club: renewal with no notice", "subline": "Cancel only up to 7 days before the annual renewal", "stat": "Renew", "description": "Renewal is automatic. Free cancellation is only up to 7 days before renewal."},
        {"headline": "Cheap flight alerts: the membership terms", "subline": "No monthly plan, annual billing only", "stat": "Alerts", "description": "There is no monthly plan. The UK price is £36 a year."},
    ],
    "smart-cover-plumbing-insurance": [
        {"headline": "Plumbing cover from £6.27 a month", "subline": "£49 excess, £250 per claim, £1,000 a year", "stat": "£6.27", "description": "Plumbing and drainage cover starts at £6.27 a month with a £49 excess."},
        {"headline": "£0 excess plumbing cover at £8.09 a month", "subline": "Same £250 claim limit and £1,000 annual cap", "stat": "£8.09", "description": "The £0 excess option is £8.09 a month on the plumbing plan."},
        {"headline": "Plumbing claim limit: £250 a claim", "subline": "£1,000 a year on the entry plan", "stat": "£250", "description": "See the monthly price, excess and claim limits before you buy plumbing cover."},
        {"headline": "Home plumbing plans, prices checked", "subline": "14-day wait for homeowners, 28 days for landlords", "stat": "Wait", "description": "Read the waiting periods and the monthly prices on the plumbing plans."},
    ],
    "st-christophers-inns-hostels": [
        {"headline": "London hostel beds from £13.90 a night", "subline": "Shepherd's Bush dorm, mixed or female-only", "stat": "£13.90", "description": "The cheapest listed dorm is £13.90 a night at London Shepherd's Bush."},
        {"headline": "Dorm bed at £13.90, private room from £48", "subline": "Capsule rooms from £30 at London Bridge", "stat": "£13.90", "description": "See dorm, capsule and private room starting prices in London."},
        {"headline": "Hostel capsules from £30 a night", "subline": "London Bridge, beside the £48 private rooms", "stat": "£30", "description": "The cheapest capsule is £30 a night. Private rooms start at £48."},
        {"headline": "18 hostel properties, prices checked", "subline": "16 own hostels plus 2 partner properties", "stat": "18", "description": "The page lists 18 live property pages and the starting bed prices."},
    ],
    "trainline-train-tickets": [
        {"headline": "Train tickets: how split tickets cut the fare", "subline": "Booking fees from 59p to £2.79, none in the app on the day", "stat": "Split", "description": "See booking fees, split-ticket savings and the refund ladder before you buy."},
        {"headline": "Train booking fees from 59p to £2.79", "subline": "No fee in the app on the day of travel", "stat": "59p", "description": "Booking fees run from 59p to £2.79. The app charges nothing on the day of travel."},
        {"headline": "Refund a train ticket: the fee ladder", "subline": "Nothing under £2, then up to £5 a ticket", "stat": "Refund", "description": "Trainline's own refund fee starts above £2 and rises with the fare."},
        {"headline": "UK train tickets: fees, refunds and delivery", "subline": "Digital tickets free, station collection £2.99", "stat": "Tickets", "description": "Read the booking fee, refund fee and ticket delivery charges."},
    ],
    "trip-com-global-hotel-deals": [
        {"headline": "Hotel deals: check the ATOL number first", "subline": "ATOL 11572 for flight-only sales", "stat": "ATOL", "description": "Trip.com holds ATOL 11572 for flight-only sales. The page names the UK company."},
        {"headline": "Global hotel stays, with the contract named", "subline": "Singapore contracting company, UK ticketing arm", "stat": "Hotel", "description": "See who you contract with and which UK company is named."},
        {"headline": "Flight-only ATOL cover: licence 11572", "subline": "A licence you can check on the ATOL site", "stat": "11572", "description": "The ATOL number is 11572, held for flight-only sales."},
        {"headline": "Trip hotel deals: company and governing law", "subline": "Singapore law on the published terms", "stat": "Terms", "description": "Read the contracting company, UK party and governing law before you book."},
    ],
    "tyres-net": [
        {"headline": "Tyres: 750 prices for one common size", "subline": "205/55 R16 from £35.58, fitting not included", "stat": "£35.58", "description": "One common tyre size listed 750 offers, from £35.58 to £150.11."},
        {"headline": "205/55 R16 tyres from £35.58", "subline": "Delivered price, fitting not included", "stat": "£35.58", "description": "The cheapest listed 205/55 R16 tyre was £35.58, with fitting extra."},
        {"headline": "Same tyre size, £35.58 to £150.11", "subline": "750 offers across 38 pages of results", "stat": "750", "description": "The page shows how wide the price spread is for one tyre size."},
        {"headline": "Tyre prices checked: what the list leaves out", "subline": "Fitting, valves and the delivered-price rule", "stat": "Tyres", "description": "Read what the listed tyre price includes, and what fitting costs extra."},
    ],
    "uk-personal-loan-calculator": [
        {"headline": "Loan calculator: rate tiers and repayments", "subline": "£7,500 at 6.8% APR saves £138.16 over 5 years", "stat": "£138.16", "description": "See how a rate tier changes the total repaid. Loans from £1,000 to £25,000."},
        {"headline": "Borrow £7,500: the 6.8% and 7.5% totals", "subline": "£138.16 less repaid over five years on the lower tier", "stat": "6.8%", "description": "The calculator compares £7,500 at 6.8% APR with £7,499 at 7.5% APR."},
        {"headline": "UK personal loans from £1,000 to £25,000", "subline": "Terms from 1 to 7 years, monthly payments in arrears", "stat": "£1,000", "description": "Work out repayments for loans from £1,000 to £25,000 over 1 to 7 years."},
        {"headline": "See the loan repayment before you apply", "subline": "Rate tiers, monthly cost and total repaid", "stat": "Loan", "description": "Use the calculator to compare rate tiers and the total amount repaid."},
    ],
    "voyager-travel-insurance-review": [
        {"headline": "Travel insurance: medical cover by tier", "subline": "£5m to £10m emergency medical, excess £150 down to £50", "stat": "£10m", "description": "Voyager medical limits run from £5 million to £10 million, with excess from £150 to £50."},
        {"headline": "Four travel cover levels, Standard to Supreme", "subline": "Medical limits and excess change by tier", "stat": "4", "description": "Compare the four Voyager levels, medical limits and excess amounts."},
        {"headline": "Excess from £150 down to £50", "subline": "The excess falls as the cover tier rises", "stat": "£50", "description": "See how the excess changes from £150 to £50 across the tiers."},
        {"headline": "Voyager travel cover, limits checked", "subline": "Trading since 1996, four published levels", "stat": "Cover", "description": "Read the cover levels, medical limits and excess before you buy."},
    ],
}


def hooks_for(slug: str) -> list[dict]:
    angles = HOOKS.get(slug) or []
    if len(angles) < 4:
        raise SystemExit(f"ERROR   {slug} needs at least 4 hand-written pin angles")
    return angles
