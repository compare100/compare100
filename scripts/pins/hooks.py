"""Hand-written Pinterest hooks. At least four angles per allowlisted page."""

# Each angle leads with what the reader gains. Hero figures always have a label.
# Amazon angles carry no prices. No em dashes. No fee or catch as the lead.

def A(headline, subline, stat, stat_label, description):
    return {
        "headline": headline,
        "subline": subline,
        "stat": stat,
        "stat_label": stat_label,
        "description": description,
    }


HOOKS = {
    "admiral-car-insurance-review": [
        A("Car insurance renewal up? See the cover before you stay", "Windscreen, courtesy car and European cover on one page", "Renewal check", "Car cover before you renew", "See what comprehensive car cover includes before you renew. Checked 20 December 2026."),
        A("See what comprehensive car cover includes", "The extras that change the real value of a policy", "Cover extras", "What the policy includes", "Compare car insurance cover levels and the extras that come with them."),
        A("Renewing car insurance? Check the cover tiers", "A plain guide to the main policy levels", "Cover tiers", "Car cover side by side", "Read the car insurance tiers and what each one includes."),
        A("Car insurance: compare the cover before you renew", "Courtesy car, windscreen and European driving", "Cover check", "Car cover on one page", "Check the car insurance cover levels before you renew."),
    ],
    "admiral-home-insurance-review": [
        A("Home insurance: see the contents limits before you buy", "Contents cover from £100,000 to £150,000", "£100,000", "Contents cover from", "See the home contents limits and the single-item rule before you buy."),
        A("Buildings cover with unlimited rebuild cost", "All three home tiers on one dated page", "Unlimited rebuild", "Buildings cover, no rebuild cap", "A guide to buildings cover, contents limits and the single-item rule."),
        A("Check the £2,000 single-item rule on home contents", "Anything above that has to be listed", "£2,000", "Single-item limit", "Check the single-item limit and the contents sums before you choose."),
        A("Home cover: limits and extras in one place", "Accidental damage is optional on the entry tier", "Contents limits", "Home contents sums", "Read the home insurance limits and which extras are included."),
    ],
    "aldermore-savings-account": [
        A("Savings rates checked this week", "Best advertised fixed rate 5.16% AER on a 3-year bond", "5.16%", "Fixed savings AER", "Compare fixed bonds, cash ISAs and notice accounts, checked 23 December 2026."),
        A("Fixed savings at 5.16% AER", "Terms from nine months to five years", "5.16%", "3-year bond AER", "The 3-year bond pays 5.16% AER. The page lists every other term."),
        A("Cash ISA at 5.15% AER, tax-free", "The 3-year fixed ISA, with the other terms listed", "5.15%", "Fixed cash ISA AER", "See the fixed cash ISA rates and the £1,000 minimum."),
        A("See the full savings ladder before you lock money away", "The 3-year bond pays more than the 5-year rate", "5.16%", "Best advertised AER", "Advertised bond rates do not rise just because the tie-in is longer."),
    ],
    "amazon-appliances": [
        A("Kitchen upgrades that make cooking effortless", "From morning coffee to quick family dinners", "Kitchen upgrades", "Small appliances that save time", "Explore small kitchen appliances, air fryers and coffee makers for easier meals at home."),
        A("Coffee machines that bring the cafe home", "Rich espresso and frothy lattes at your own pace", "Cafe at home", "Coffee machines picked for you", "Find espresso makers, filter machines and bean-to-cup coffee kit for your kitchen."),
        A("Small kitchen gadgets that punch above their weight", "Air fryers, blenders and slow cookers for busy days", "Smart gadgets", "Everyday kitchen helpers", "See practical kitchen upgrades that cut down dinner prep and make cooking simpler."),
        A("Energy-saving appliances for everyday cooking", "Compact multi-cookers and mini ovens for modern homes", "Daily cooking", "Energy-smart kitchen kit", "Compare versatile kitchen appliances designed for quick, wholesome family cooking."),
    ],
    "amazon-childrens-fashion": [
        A("Kids' winter outfits sorted for chilly days", "Cosy parkas, soft fleeces and warm knitted sets", "Winter sorted", "Layers built for outdoor play", "Browse warm children's coats, thermals and everyday winter wardrobe essentials."),
        A("Everyday school-run layers that hold up to play", "Durable jumpers, comfy joggers and waterproof jackets", "School-run ready", "Durable everyday kidswear", "Explore easy-care children's clothing made for school days, weekend outings and playtime."),
        A("Warm footwear and waterproofs for outdoor adventures", "Insulated winter boots and puddle-ready wellies", "Outdoor layers", "Waterproofs and winter shoes", "Find weather-ready kids' coats, warm footwear and rainy-day essentials for outdoor fun."),
        A("Playground-ready outfits made for busy mornings", "Soft cotton tops, sturdy trousers and easy winter sets", "Playground ready", "Comfortable children's clothing", "Discover comfortable children's clothes designed to make morning dressing effortless."),
    ],
    "amazon-computers": [
        A("Home office upgrades that make a difference", "Crisp monitors, ergonomic mice and fast Wi-Fi hubs", "Office upgrades", "Desk setups that boost focus", "See reliable home office kit, accessories and screens to create a comfortable workspace."),
        A("Lightweight laptops ready for work and travel", "Slim designs, long battery life and fast solid-state drives", "Work and travel", "Lightweight laptops for daily use", "Explore portable laptops designed for hybrid working, everyday study and streaming on the go."),
        A("Crisp monitors and desktop kit for productive days", "Extra screen space for smooth multitasking at home", "Productive days", "Monitors and home desktop gear", "Find ultrawide and dual-screen monitors that make working from home feel organised and clear."),
        A("Reliable laptops for study, streaming and everyday tasks", "Fast startup, bright displays and all-day battery life", "Everyday laptops", "Built for study and streaming", "Discover practical laptops and everyday computing essentials for students and families."),
    ],
    "amazon-fitness-wearables": [
        A("Fitness trackers to kickstart your winter goals", "Daily step counts, sleep tracking and workout stats", "Winter goals", "Track steps, sleep and workouts", "Find smart fitness bands and trackers to monitor daily activity, rest and motivation."),
        A("Smartwatches that keep you connected on the move", "Heart-rate tracking, phone alerts and long battery life", "Stay connected", "Smartwatches for active days", "Explore versatile smartwatches with workout modes, notification alerts and all-day tracking."),
        A("Track workouts, recovery and sleep with ease", "Clear metrics that help you build a healthy routine", "Healthy habits", "Activity and recovery insights", "See wearable fitness trackers designed to keep daily wellness goals simple and achievable."),
        A("Lightweight sports watches built for outdoor runs", "Accurate GPS pace, water resistance and durable bands", "Outdoor runs", "Sports watches for daily training", "Discover lightweight sports watches engineered for running, cycling and outdoor workouts."),
    ],
    "amazon-floorcare": [
        A("Cordless vacuums worth a look this winter", "Lightweight stick models that reach every corner", "Cordless clean", "Stick vacuums worth a look", "Explore lightweight cordless vacuums with swivel heads and long runtimes for effortless clean-ups."),
        A("Stick vacuums that make daily clean-ups easy", "Quick grab-and-go cleaning for busy family homes", "Quick clean-ups", "Effortless stick floorcare", "See modern stick vacuums designed for quick daily sweeps on hard floors and deep carpets."),
        A("Tackle pet hair and muddy winter hallways", "Motorised brush heads and tangle-free suction tools", "Pet hair ready", "Deep cleaning for busy floors", "Find powerful floorcare machines built to lift stubborn pet hair, mud and winter grit with ease."),
        A("Quiet, compact vacuums for smaller spaces", "Slim storage designs with powerful suction on all floors", "Compact living", "Lightweight and easy to store", "Discover space-saving vacuums ideal for flats, stairs and compact modern homes."),
    ],
    "amazon-furniture": [
        A("Living room refreshes: stylish seating and tables", "Comfortable armchairs, modern sideboards and coffee tables", "Room refresh", "Seating and stylish storage", "Explore living room furniture pieces that bring comfort, warmth and clean lines into your home."),
        A("Space-saving storage ideas for calmer rooms", "Clever shelving units, shoe racks and modular cupboards", "Calmer rooms", "Clever space-saving storage", "Find practical storage solutions designed to declutter hallways, bedrooms and family living spaces."),
        A("Create a cosy reading corner at home", "Deep-seated accent chairs, floor lamps and side tables", "Cosy corner", "Accent seating and warm corners", "Discover comfortable armchairs and warm accent furniture to carve out a relaxing spot to unwind."),
        A("Dining and kitchen tables made for gathering", "Extendable tables and sturdy chairs for family dinners", "Family dinners", "Dining setups made for sharing", "See dining tables, benches and chair sets designed for relaxed weekend brunches and dinners."),
    ],
    "amazon-gaming-and-accessories": [
        A("Gaming gifts for every budget this season", "Wireless controllers, headsets and high-speed memory cards", "Gaming gifts", "Accessories for every player", "Browse gaming accessories, controllers, headsets and storage upgrades for consoles and PC."),
        A("Pro-style controllers and headsets for better play", "Crisp spatial audio, textured grips and custom buttons", "Better play", "Immersive sound and precision control", "Explore high-performance gaming controllers and surround-sound headsets for serious players."),
        A("Level up your desk with smart gaming lighting", "Custom colour bars, desk pads and headphone stands", "Desk setup", "Gaming lights and desk essentials", "Find gaming setup upgrades, cable management and ambient desk lighting for cleaner play spaces."),
        A("Comfortable gaming chairs built for long sessions", "Ergonomic lumbar support, adjustable arms and breathable mesh", "Long sessions", "Ergonomic gaming comfort", "Discover supportive gaming chairs designed to keep you comfortable through long gaming evenings."),
    ],
    "amazon-groceries": [
        A("Pantry favourites and quick dinner shortcuts", "Quality pasta sauces, hearty grains and store-cupboard staples", "Pantry restock", "Dinner shortcuts and cupboard staples", "Stock up on everyday kitchen staples, cooking sauces and quick dinner ingredients delivered home."),
        A("Artisan coffee, teas and healthy breakfast picks", "Whole bean roasts, herbal infusions and wholesome granolas", "Morning ritual", "Artisan blends and breakfast picks", "Explore speciality coffee beans, loose-leaf teas and breakfast treats for slow weekend mornings."),
        A("Snack cupboard restocks for busy family weeks", "Wholesome snack bars, dried fruit and savoury favourites", "Family snacks", "Restock the snack cupboard", "Find tasty lunchbox fillers, afternoon pick-me-ups and wholesome family snack multipacks."),
        A("Effortless home cooking with quality ingredients", "Aromatic spices, extra virgin olive oils and speciality tins", "Home cooking", "Quality cooking ingredients", "See premium cooking oils, marinades and gourmet store-cupboard ingredients for richer meals."),
    ],
    "amazon-health-and-beauty": [
        A("Winter skincare saviours for glowing skin", "Hydrating serums, nourishing face creams and gentle balms", "Winter glow", "Nourishing skincare essentials", "Explore restorative moisturisers, gentle cleansers and barrier serums for chilly weather."),
        A("Salon-style hair styling tools at home", "Ionic hair dryers, smooth straighteners and hot air wands", "Salon style", "Hair tools for smooth styling", "Discover hot air brushes, ceramic stylers and fast dryers for effortless hair routines at home."),
        A("Relaxing bath and body rituals to unwind", "Epsom bath salts, soothing oils and scented body washes", "Time to unwind", "Bath and body care rituals", "Find calming body scrubs, aromatic soaks and rich moisturisers to create a spa-like evening at home."),
        A("Daily wellness and self-care essentials", "Gentle facial cleansers, rich hand balms and lip care", "Daily wellness", "Everyday self-care favourites", "Browse nourishing self-care staples designed to soothe winter skin and keep daily routines simple."),
    ],
    "amazon-mens-fashion": [
        A("Men's winter layers: warm jackets and knitwear", "Heavyweight fleeces, tailored overcoats and wool jumpers", "Winter layers", "Jackets and knitwear for cold days", "Explore classic wool coats, warm knitted jumpers and weather-resistant jackets for chilly days."),
        A("Everyday casual staples for effortless style", "Comfortable cotton tees, relaxed overshirts and dark denim", "Effortless style", "Casual everyday wardrobe picks", "Find versatile men's casualwear, overshirts and clean denim made for easy weekend dressing."),
        A("Sturdy winter boots and weather-ready footwear", "Classic Chelsea boots, waterproof lace-ups and warm trainers", "Sturdy boots", "Weather-ready winter footwear", "Browse comfortable men's leather boots, walking shoes and weather-resistant winter footwear."),
        A("Smart-casual tailoring for weekend gatherings", "Structured blazers, Oxford shirts and comfortable chinos", "Smart casual", "Tailored pieces for evenings out", "Discover sharp blazers, classic shirts and well-fitted trousers for dinners and social events."),
    ],
    "amazon-smart-things": [
        A("Smart lighting to set the mood in every room", "Warm dimmable bulbs, colourful lightstrips and simple timers", "Smart lighting", "Mood lighting in every room", "Explore smart bulbs and lightstrips controlled from your phone or voice for cosy home evenings."),
        A("Smart speakers that fill your home with music", "Crisp sound, hands-free voice control and room-to-room audio", "Crisp sound", "Smart speakers for music and podcasts", "See compact smart speakers that play your favourite playlists, radio stations and podcasts on demand."),
        A("Keep an eye on the front door from your phone", "Crisp video doorbells, motion alerts and two-way talk", "Front door view", "Video doorbells and home alerts", "Find video doorbells and smart security cameras that send instant phone alerts when visitors arrive."),
        A("Smart plugs that take the hassle out of routines", "Automate lamps, heaters and appliances with quick schedules", "Easy routines", "Automate lamps and appliances", "Discover compact smart plugs that turn everyday lamps and kitchen gadgets on and off automatically."),
    ],
    "amazon-televisions": [
        A("Cinematic 4K screens for cosy movie nights", "Vibrant HDR colours, deep contrast and slim surrounds", "Movie nights", "Cinematic 4K screens for home", "Explore Ultra HD 4K smart televisions with rich colour and immersive displays for family viewing."),
        A("Smart TVs with all your favourite streaming apps", "Instant access to live television, boxsets and movie channels", "Streaming ready", "All your streaming apps built in", "Find intuitive smart TVs with built-in voice remotes and all the major UK streaming channels ready."),
        A("Slim flat-screen TVs that elevate your living room", "Minimalist bezels, cable management and clean wall-mount designs", "Living room style", "Slim displays that look smart", "Discover sleek, slimline televisions designed to blend seamlessly into modern living room decor."),
        A("Fast-refresh gaming screens for smooth action", "High frame rates, low input lag and responsive game modes", "Smooth gaming", "High-refresh gaming screens", "See responsive smart TVs equipped with dedicated game modes for smooth, tear-free console play."),
    ],
    "amazon-womens-fashion": [
        A("Cosy winter boots, picked for you", "Lined leather ankle boots, sturdy treads and Chelsea styles", "Cosy boots", "Winter boots picked for you", "Browse comfortable, weather-ready winter boots crafted for chilly morning walks and city days."),
        A("Effortless knitwear and warm winter coats", "Soft wool-blend wraps, chunky cardigans and quilted parkas", "Winter knitwear", "Warm coats and soft layers", "Explore warm women's coats, relaxed knits and textured jumpers for effortless cold-weather style."),
        A("Versatile midi dresses that dress up or down", "Flattering cuts, soft floral prints and comfortable fabrics", "Midi dresses", "Versatile dresses for any occasion", "Find relaxed midi dresses that pair naturally with ankle boots for weekend outings and dinners."),
        A("Everyday denim and comfortable casual layers", "Flattering high-rise jeans, relaxed tees and soft sweatshirts", "Casual layers", "Comfortable everyday denim", "Discover well-fitting jeans and soft casual layers made for comfortable everyday wear."),
    ],
    "autodoc-vehicle-parts": [
        A("Car parts: see delivery before you order", "Standard delivery £8.45 below £130", "£8.45", "Parts delivery under £130", "See parts delivery charges, dispatch times and who you contract with."),
        A("Brake pads plus delivery: the full parts cost", "A worked example on the page", "Delivered cost", "Delivered parts example", "The page works a delivered brake-pad example and the delivery bands."),
        A("Vehicle parts from a 7.8 million catalogue", "Dispatch in 1 to 2 working days", "7.8m", "Parts in the catalogue", "Check the catalogue size, dispatch time and delivery charges."),
        A("See who sells the part, and who ships it", "Seller, UK company and delivery rules", "Seller named", "Who you contract with", "Read the contracting party and the UK delivery terms."),
    ],
    "backpackers-com-hostels": [
        A("Hostel stays: compare before you book", "Dorms, private rooms and booking rules", "Dorm or room", "Compare hostel rooms", "Compare hostel options and the booking terms before you reserve."),
        A("Budget beds: dorm or private room", "What hostel hubs list", "2 room types", "Dorm or private room", "See how hostel listings work and which booking terms matter."),
        A("UK hostel search, with the rules in view", "Providers, room types and cancellation notes", "Booking rules", "Hostel booking checks", "A short hub for hostel stays, with providers and terms."),
        A("Book a hostel with the terms in view", "Deposits, arrival times and inclusions", "Terms first", "Hostel terms first", "Read the hostel booking notes before you pay."),
    ],
    "breeze-esim-review": [
        A("Travel eSIM: data plans you can set up in minutes", "Fixed plans from 1GB to 100GB", "1GB to 100GB", "Travel data plans", "See eSIM coverage, plan sizes and who operates the service."),
        A("190+ countries on one travel eSIM", "Fixed and unlimited plans", "190+", "Countries on one eSIM", "The review covers country reach and plan sizes."),
        A("Short trip or heavy use: pick the data plan", "1GB to 100GB, plus day plans", "Plan sizes", "Match the plan to the trip", "Match the eSIM plan to the trip length before you install it."),
        A("eSIM setup before you fly", "Coverage and plan sizes, checked", "Coverage check", "eSIM coverage checked", "Read the coverage claim and plan range."),
    ],
    "brittany-ferries-ferry-tickets": [
        A("UK to France ferries from £265", "Portsmouth to Santander, seat fare", "£265", "Ferry fare from", "See example ferry fares, cabin prices and the fare types."),
        A("Ferry tickets: Early Bird, Standard or Flexi", "Flexi allows changes up to four hours before sailing", "3 fare types", "Ferry fare types", "Compare the three fare types and what each one lets you change."),
        A("A cabin on the Santander sailing from £314", "Inside 4-berth cabin, beside the seat fare", "£314", "Cabin fare from", "The page lists the seat fare and the cabin fare."),
        A("14 ferry routes: check the fare rules", "UK, France, Spain and Ireland ports", "14", "Ferry routes listed", "Read the network, example fares and change rules."),
    ],
    "buy-car-parts-vehicle-parts": [
        A("Car parts: see who you buy from", "Seller details and delivery on one page", "Seller named", "Seller and delivery", "See who sells the parts, the delivery charge and the catalogue claim."),
        A("Parts delivery £8.45: check the basket first", "Standard delivery, VAT already in the price", "£8.45", "Standard parts delivery", "Delivery is £8.45 on smaller orders."),
        A("Over 5 million car parts, one checkout", "Catalogue size, seller and delivery", "5m", "Parts in the catalogue", "Read the range claim and the seller details."),
        A("Vehicle parts: seller, VAT and delivery", "What the site publishes", "VAT included", "Parts price includes VAT", "A plain check of the parts seller, VAT and delivery terms."),
    ],
    "carphone-warehouse-new-phone-contract-deals": [
        A("New phone contracts from £11.99 a month", "See the later April price on the same deal", "£11.99", "Pay monthly from", "See the starting monthly price and the later April increase."),
        A("Pay monthly phones from £11.99 a month", "£5 up front on the cheapest listed deal", "£11.99", "Handset deal from", "The cheapest listed pay-monthly deal starts at £11.99 a month."),
        A("See the 24-month cost, not just month one", "Two April increases change the total", "24", "Month contract length", "The page shows the starting price and the price after the April rises."),
        A("Phone contracts: 131 deals, one cost check", "Handset deals with the April price rises", "131", "Handset deals listed", "Compare the listed handset deals and the mid-contract increases."),
    ],
    "carphone-warehouse-phones": [
        A("Pay monthly handsets from £14.99 a month", "Free delivery on the listed deals", "£14.99", "Handset deals from", "See the starting handset price and SIM-only from £6."),
        A("SIM only from £6 a month, beside the phones", "Plans over 1, 12 and 24 months", "£6 a month", "SIM-only deals from", "The phones page also lists SIM-only plans from £6 a month."),
        A("Handset deals with free delivery", "Networks and deal counts on one page", "Free delivery", "On the listed handset deals", "Check which networks are sold and how many deals are listed."),
        A("Phone shop check: deals, delivery and networks", "Who operates the shop", "Deal check", "Handset deals checked", "Read the network list and starting prices before you buy."),
    ],
    "carphone-warehouse-sim-only": [
        A("UK SIM-only deals from £6 a month", "25GB, unlimited minutes and texts", "£6 a month", "SIM-only deals from", "The cheapest listed SIM-only plan is £6 a month for 25GB."),
        A("SIM-only from £6: 25GB on a rolling month", "£0 up front on every listed plan", "£6 a month", "25GB SIM a month", "See the £6 plan and the higher-data rolling deals."),
        A("120GB for £9 a month, or unlimited for £14", "1-month rolling high-data plans", "£9 a month", "120GB SIM a month", "The page lists £9 for 120GB and £14 for unlimited data."),
        A("15 SIM-only plans, checked this month", "Rolling and 24-month plans", "15", "SIM-only plans listed", "Compare the 15 listed SIM-only plans."),
    ],
    "category/insurance/uk-travel-insurance-providers": [
        A("UK travel insurance from £3.60", "Four days in Europe, checked 28 December", "£3.60", "Europe trip cover from", "Single-trip Europe cover starts from £3.60. Annual cover starts from £10.95."),
        A("Europe trip cover from £3.60", "Five cover levels on one hub", "£3.60", "Single-trip cover from", "See the starting single-trip price and the five levels."),
        A("Annual travel cover from £10.95", "The hub's annual example", "£10.95", "Annual cover from", "Annual multi-trip cover starts from £10.95 on the checked example."),
        A("Travel insurance providers, one comparison", "Medical limits, excess and starting prices", "Cover check", "Travel cover side by side", "Compare UK travel insurance providers, prices and medical limits."),
    ],
    "catered-ski-chalets-hostels": [
        A("Catered ski weeks: compare the chalet stays", "Five chalets, four resorts, three countries", "5 chalets", "Catered chalet weeks", "See the chalet estate, resort list and what the week prices include."),
        A("A catered ski week, with the inclusions listed", "Austria, France and Italy chalets", "Ski week", "Catered ski stays", "Read the chalet list and the booking notes."),
        A("Ski chalets across three countries", "Gerlos to St Anton", "3 countries", "Chalets in three countries", "Compare the catered ski chalets and the booking protections."),
        A("See the chalet list before you book a ski week", "Published week prices and resort names", "Chalet list", "Ski stays compared", "Read the estate and the published inclusions."),
    ],
    "compare-uk-mobile-deals": [
        A("UK SIM-only deals from £6 a month", "Pay monthly, SIM free and SIM only", "£6 a month", "SIM-only deals from", "Compare UK mobile deals, including SIM-only from £6 a month."),
        A("Mobile deals: SIM only, pay monthly, SIM free", "Starting prices on one hub", "£6 a month", "SIM-only deals from", "See the mobile hub's starting prices and deal types."),
        A("Pay monthly phones and SIM-only, side by side", "Handset totals and monthly prices", "£6 a month", "SIM-only deals from", "The mobiles hub puts SIM-only and handset deals together."),
        A("Compare UK mobile deals before you switch", "Checked 20 December 2026", "Switch check", "Mobile deals checked", "Read the mobile hub before you change network."),
    ],
    "compare-uk-travel-deals": [
        A("UK travel deals: insurance, stays and tickets", "Europe trip cover from £3.60", "£3.60", "Europe trip cover from", "The travel hub links insurance, hotels, ferries and tickets."),
        A("Travel insurance from £3.60, plus the rest of the trip", "Annual cover from £10.95", "£3.60", "Trip cover from", "Start with the travel insurance prices, then the other comparisons."),
        A("Plan the trip: cover, rooms and crossings", "Travel comparisons on one hub", "Trip check", "Travel deals in one place", "Use the travel hub to check insurance, hotels and ferries."),
        A("Compare UK travel deals in one place", "Insurance, hotels, ferries and tickets", "Trip hubs", "Trip comparisons", "A single hub for the travel comparisons."),
    ],
    "coverwise-travel-insurance": [
        A("Travel insurance from £3.60, with £20m medical", "Five levels, Standard Plus to Platinum", "£3.60", "Single-trip cover from", "Single-trip cover starts from £3.60. Medical cover is £20,000,000 on every level."),
        A("£20,000,000 medical cover on all five levels", "Excess depends on the level", "£20m", "Emergency medical cover", "Every level includes £20,000,000 emergency medical cover."),
        A("Cancellation cover from £1,000 to £6,000", "Standard Plus to Platinum", "£6,000", "Cancellation cover up to", "Cancellation limits rise across the five levels."),
        A("Five travel cover levels, one medical limit", "Checked 20 December 2026", "5", "Travel cover levels", "Compare the five levels and the shared medical limit."),
    ],
    "cynergy-bank-savings-account": [
        A("Savings rates checked: 5.36% on a one-year bond", "£1,000 minimum, notice accounts and ISAs listed", "5.36%", "One-year bond AER", "The one-year fixed bond pays 5.36% AER."),
        A("One-year bond at 5.36% AER", "Longer advertised terms currently pay less", "5.36%", "Fixed savings AER", "New savers get 5.36% AER on the one-year bond."),
        A("120-day notice savings at 4.18% AER", "Access without a fixed tie-in", "4.18%", "120-day notice AER", "The 120-day notice account pays 4.18% AER."),
        A("Online ISA at 4.15% AER, from £1", "Transfers in accepted", "4.15%", "Online ISA AER", "The Online ISA pays 4.15% AER and opens with £1."),
    ],
    "game-over-bean-bags": [
        A("Gaming bean bags from £39.99 delivered", "Mini gaming seat, free mainland UK delivery", "£39.99", "Gaming seat delivered", "The Mini Gaming Bean Bag is £39.99 delivered."),
        A("A gaming seat for £39.99, delivered", "51 x 47 x 46cm", "£39.99", "Mini seat, delivered", "See the Mini seat price, the Classic chair and bead packs."),
        A("Classic gaming chair at £74.99", "L83cm, filling listed", "£74.99", "Classic chair price", "The Classic chair is listed at £74.99."),
        A("Bean bag range from £22.99", "28 products listed", "£22.99", "Bean bags from", "Compare the gaming seat prices, sizes and beads."),
    ],
    "gusto-camp-campsites-and-resorts": [
        A("Campsite stays in Italy and Austria", "Mobile homes and safari tents", "2 countries", "Campsite stays listed", "See the campsite stays and the booking terms."),
        A("Italy and Austria campsite stays", "Established sites, with the operator named", "Italy, Austria", "Campsite resorts", "The stays are in Italy and Austria. Read the terms first."),
        A("Campsite resorts, with the booking rules", "Operator details and destinations", "Booking rules", "Campsite booking terms", "Read the operator notes before you book."),
        A("See the campsite destinations before you book", "Mobile homes and safari tents", "Stay list", "Where the stays are", "Check the destinations and the published terms."),
    ],
    "hey-broadband": [
        A("Full fibre from £23 a month", "150Mbps symmetrical, 24-month term", "£23 a month", "Full fibre a month", "The entry package is 150Mbps at £23 a month."),
        A("150Mbps broadband at £23 a month", "See the later April prices too", "£23 a month", "150Mbps a month", "See the £23 start price and the later rises."),
        A("900Mbps symmetrical at £43 a month", "The top package on a 24-month term", "£43 a month", "900Mbps a month", "The top package is 900Mbps at £43 a month."),
        A("Broadband packages: 150Mbps to 900Mbps", "Monthly prices on one page", "150Mbps", "Full fibre speeds from", "Compare the broadband packages and speeds."),
    ],
    "home-emergency-assist-plumbing-insurance": [
        A("Home emergency cover from £9.78 a month", "£1,000 a claim, £3,000 a year", "£9.78", "Home emergency from", "Complete home emergency cover is £9.78 a month."),
        A("Plumbing emergency cover: £1,000 a claim", "£3,000 a year on the Complete plan", "£1,000", "Claim limit", "See the monthly price and claim limits."),
        A("Choose the excess that suits the plan", "£0, £60 or £95 options", "£0 excess", "Home emergency option", "You can choose the excess on the home emergency plans."),
        A("Home emergency plans, checked", "Monthly prices and claim caps", "Plan check", "Emergency plans compared", "Compare the home emergency plans and claim limits."),
    ],
    "hostelling-international-hostels": [
        A("Hostelling International: 2,300 hostels", "Membership and booking terms", "2,300", "HI hostels worldwide", "See the HI network size, membership and booking terms."),
        A("HI membership and hostel booking terms", "More than 2.63 million members", "2,300", "HI hostels worldwide", "Read how HI membership and hostel bookings work."),
        A("Youth hostels: who runs the HI network", "The federation and the London office", "HI network", "Who runs HI hostels", "The page names the legal entity and the network size."),
        A("Book an HI hostel with the terms in view", "Membership and booking notes", "Booking terms", "HI booking terms", "Check the HI booking terms before you travel."),
    ],
    "hostelworld-hostels": [
        A("Hostelworld: see the deposit before you book", "About 12% to 15% at booking", "12% to 15%", "Deposit at booking", "See how the Hostelworld deposit works."),
        A("Around 17,000 hostels in 180+ countries", "Reviews from guests who stayed", "17,000", "Hostels listed", "The review covers the listing size and the deposit."),
        A("Pay a deposit now, the balance at the hostel", "Most of the stay is paid on arrival", "15%", "Deposit up to", "The deposit is taken at booking. The balance is paid at the property."),
        A("Hostel booking: reviews from real stays", "13.7 million guest reviews", "Guest reviews", "From guests who stayed", "Read the deposit rule and how reviews are collected."),
    ],
    "hotelplanner-hotels": [
        A("Group hotel rates: how the bidding works", "Nine rooms a night for the group guarantee", "9 rooms", "Group rate a night", "See how group hotel bidding works."),
        A("Hotel group bookings from 9 rooms a night", "The published group-rate threshold", "9", "Rooms a night", "The group rate guarantee starts at 9 rooms per night."),
        A("See who you contract with on a group stay", "The booking company and the UK office", "Contract named", "Group hotel contract", "Read the contracting parties and the group booking rules."),
        A("Hotel group rates, checked", "Bidding and the room threshold", "Group rates", "Group hotel bidding", "A plain guide to group hotel rates."),
    ],
    "laterooms-hotel-deals": [
        A("Last-minute hotels: London from £34 a night", "UK lead-in from £18", "£34 a night", "London hotels from", "Lead-in prices start from £18 in the UK and £34 in London."),
        A("UK hotel rooms from £18 a night", "England from £26, London from £34", "£18 a night", "UK hotels a night", "See the published lead-in hotel prices by area."),
        A("London hotels from £34, City from £45", "Luxury London lead-in from £80", "£34 a night", "London hotels a night", "The page lists London lead-in prices."),
        A("Last-minute hotel deals, prices checked", "Who supplies the rooms", "Lead-in prices", "Lead-in prices checked", "Read the lead-in prices and how you pay."),
    ],
    "lg-uk-televisions": [
        A("LG TVs: 12-month warranty, parts and labour", "Longer panel cover on selected OLED ranges", "12 months", "TV warranty", "See the TV warranty and the collection terms."),
        A("12-month TV warranty, parts and labour", "5-year panel-only cover on selected OLED", "12 months", "Parts and labour", "Standard TV cover is 12 months."),
        A("LG televisions: warranty and returns", "14-day change-of-mind returns", "12 months", "TV warranty", "Read the warranty, returns window and UK company details."),
        A("See the TV warranty before you buy", "Parts, labour and panel cover", "12 months", "What the TV cover includes", "Check the warranty terms on the television page."),
    ],
    "luxury-escapes-exclusive-hotel-deals": [
        A("Member hotel stays from £219 for two nights", "Member and non-member prices shown", "£219", "Two nights from", "The cheapest offers seen were £219 for two nights."),
        A("Member savings of £20 to £70 a stay", "The gap on the offers that were read", "£70", "Member saving up to", "Published member savings ran from £20 to £70."),
        A("Two nights from £219, member price", "Edinburgh and Porto offers", "£219", "Member stay from", "See the cheapest two-night offers."),
        A("Hotel escapes: member price beside the public price", "Checked 8 October 2026", "Member price", "Both prices shown", "Every offer shows the member price next to the public price."),
    ],
    "mymoneycomparison-breakdown-insurance-review": [
        A("Breakdown cover: up to 10 quotes from one form", "A comparison service", "10", "Breakdown quotes", "One form can return quotes from up to 10 UK breakdown providers."),
        A("Compare breakdown quotes in one go", "The firm introduces you to providers", "10 quotes", "One form, several quotes", "Read how the quote panel works."),
        A("Breakdown insurance quotes from £15.49", "Example prices on the page", "£15.49", "Example quote from", "See the example breakdown prices."),
        A("Breakdown comparison, checked", "Who runs the form", "10 quotes", "Breakdown cover compared", "Read who operates the comparison."),
    ],
    "online-car-parts-uk-vehicle-parts": [
        A("Car parts: see who sells them", "Address, register number and seller", "Seller named", "Seller details", "The page shows the seller behind the site."),
        A("Vehicle parts delivery from £8.45", "The under-£130 delivery charge", "£8.45", "Parts delivery from", "See the delivery charge and who sells the parts."),
        A("See who sells the parts on this site", "The contracting seller is named", "Seller named", "Who you contract with", "Read the seller details before you order."),
        A("Online car parts, seller checked", "Owner, seller and delivery", "Seller check", "Parts seller checked", "Read the ownership and delivery notes."),
    ],
    "park-and-go-airport-parking": [
        A("Heathrow parking: eight days from £81", "Self-park, keep your keys", "£81", "Heathrow parking from", "The cheapest Heathrow quote for eight days was £81."),
        A("Airport parking: compare before you book", "Over 70 car parks at 20+ UK airports", "Parking quotes", "Airport parking quotes", "Compare airport parking quotes."),
        A("Manchester parking from £44.99", "Park and ride, the cheapest quote", "£44.99", "Manchester parking from", "The cheapest overall quote was £44.99."),
        A("See Heathrow parking quotes side by side", "Same eight days, different car parks", "£81", "Eight-day parking from", "Compare the Heathrow quotes for the same dates."),
    ],
    "purple-parking-airport-parking": [
        A("Gatwick parking: compare before you book", "Park and ride from £4.21 a day", "£4.21", "Gatwick parking a day", "Gatwick park and ride starts from £4.21 a day."),
        A("Gatwick park and ride from £4.21 a day", "£33.75 for an 8-day stay", "£4.21", "Park and ride a day", "See the Gatwick and Heathrow park-and-ride prices."),
        A("Heathrow park and ride from £5.12 a day", "£40.95 for 8 days", "£5.12", "Heathrow parking a day", "Heathrow park and ride starts from £5.12 a day."),
        A("Park and ride or meet and greet", "Meet and greet from £5.87 a day at Gatwick", "£5.87", "Meet and greet a day", "Compare park and ride with meet and greet."),
    ],
    "saga-travel-insurance-review": [
        A("Travel insurance from age 50", "Plus cover: £20,000,000 medical", "50+", "Travel cover from age", "Saga travel insurance starts at age 50."),
        A("£20,000,000 medical cover on Plus", "Cancellation up to £20,000", "£20m", "Emergency medical cover", "The Plus level lists £20 million medical cover."),
        A("Over-50s travel cover, limits checked", "Medical, cancellation and baggage", "Plus limits", "Plus cover limits", "Read the age rule and the Plus cover limits."),
        A("See the Plus cover limits before you buy", "Baggage up to £10,000", "£10,000", "Baggage cover up to", "Check the published Plus limits."),
    ],
    "samboat-boat-rental": [
        A("Boat hire: 50,000 boats to choose from", "161 boats listed in the UK", "50,000", "Boats listed", "See the fleet size and the rental contract."),
        A("Hire a yacht from a 50,000-boat fleet", "More than 1,400 destinations", "50,000", "Boats listed to hire", "The fleet lists more than 50,000 boats."),
        A("161 boats listed in the United Kingdom", "Part of the worldwide fleet", "161", "UK boats listed", "The UK listing count sits inside a larger fleet."),
        A("Boat rental: see the fleet before you book", "Destinations and boat types", "Fleet check", "Boat hire checked", "Read the fleet notes before you book."),
    ],
    "secret-flight-club-cheap-flights": [
        A("Flight deal alerts for £36 a year", "7-day trial, then annual membership", "£36", "Flight alerts a year", "Membership is £36 a year after a 7-day trial."),
        A("£36 a year for cheap flight alerts", "Annual billing, no monthly plan", "£36", "Annual membership", "The UK price is £36 a year."),
        A("See the flight-club membership terms", "Trial, renewal and cancellation window", "£36", "Flight alerts a year", "Read the membership terms before you start a trial."),
        A("Cheap flight alerts: the annual price", "£36 a year after the trial", "£36", "A year of alerts", "There is no monthly plan. The UK price is £36 a year."),
    ],
    "smart-cover-plumbing-insurance": [
        A("Plumbing cover from £6.27 a month", "£250 per claim, £1,000 a year", "£6.27", "Plumbing cover from", "Plumbing and drainage cover starts at £6.27 a month."),
        A("£0 excess plumbing cover at £8.09 a month", "Same claim limits", "£8.09", "Plumbing cover a month", "The £0 excess option is £8.09 a month."),
        A("Plumbing claim limit: £250 a claim", "£1,000 a year on the entry plan", "£250", "Claim limit", "See the monthly price and claim limits."),
        A("Home plumbing plans, prices checked", "Monthly prices on one page", "Plan prices", "Plumbing cover compared", "Read the monthly prices on the plumbing plans."),
    ],
    "st-christophers-inns-hostels": [
        A("London hostel beds from £13.90 a night", "Shepherd's Bush dorm", "£13.90", "Dorm bed from", "The cheapest listed dorm is £13.90 a night."),
        A("Dorm bed at £13.90, private room from £48", "Capsule rooms from £30", "£13.90", "London dorm from", "See dorm, capsule and private room prices."),
        A("Hostel capsules from £30 a night", "London Bridge", "£30", "Capsule room from", "The cheapest capsule is £30 a night."),
        A("18 hostel properties, prices checked", "Starting bed prices listed", "18", "Hostel properties", "The page lists 18 property pages and starting prices."),
    ],
    "trainline-train-tickets": [
        A("Train tickets: how split tickets cut the fare", "See the fare options before you buy", "Split tickets", "Split tickets explained", "See split-ticket savings and the ticket options before you buy."),
        A("UK train tickets, with the fare options clear", "Digital tickets and station collection", "Fare options", "UK rail fares", "Read the ticket options and delivery choices."),
        A("See split tickets before you buy a rail fare", "How a split can lower the price", "Split tickets", "See the fare before you buy", "The page explains how split tickets work."),
        A("Train tickets: compare the fare before you travel", "Digital tickets are free to download", "Split tickets", "Train tickets checked", "Read the fare options before you buy."),
    ],
    "trip-com-global-hotel-deals": [
        A("Hotel deals: the ATOL number is published", "ATOL 11572 for flight-only sales", "ATOL 11572", "Licence you can check", "The page names the UK company and the ATOL number."),
        A("Global hotel stays, with the contract named", "The contracting company is listed", "Contract named", "Who you book with", "See who you contract with."),
        A("Flight-only ATOL cover: licence 11572", "A licence you can check", "11572", "ATOL licence", "The ATOL number is 11572."),
        A("Trip hotel deals: company named", "Contracting party on the page", "Company named", "Hotel booking party", "Read the contracting company before you book."),
    ],
    "tyres-net": [
        A("Tyres: 750 prices for one common size", "205/55 R16 from £35.58", "£35.58", "205/55 R16 from", "One common tyre size listed 750 offers, from £35.58."),
        A("205/55 R16 tyres from £35.58", "Delivered price, fitting extra", "£35.58", "Tyre price from", "The cheapest listed 205/55 R16 tyre was £35.58."),
        A("Same tyre size, prices from £35.58", "750 offers on one search", "750", "Tyre offers listed", "The page shows the price spread for one tyre size."),
        A("Tyre prices checked for a common size", "What the listed price includes", "£35.58", "205/55 R16 tyres from", "Read what the listed tyre price includes."),
    ],
    "uk-personal-loan-calculator": [
        A("Loan calculator: see the repayment first", "£7,500 over 5 years, rate tiers compared", "£7,500", "Example loan amount", "See how a rate tier changes the total repaid."),
        A("Borrow £7,500: compare the rate tiers", "6.8% APR against 7.5% APR", "6.8%", "Example APR", "The calculator compares two rate tiers."),
        A("UK personal loans from £1,000 to £25,000", "Terms from 1 to 7 years", "£1,000", "Loans from", "Work out repayments for loans from £1,000 to £25,000."),
        A("See the loan repayment before you apply", "Monthly cost and total repaid", "£7,500", "Example loan repayment", "Compare rate tiers and the total amount repaid."),
    ],
    "voyager-travel-insurance-review": [
        A("Travel insurance: medical cover by tier", "£5m to £10m emergency medical", "£10m", "Medical cover up to", "Medical limits run from £5 million to £10 million."),
        A("Four travel cover levels, Standard to Supreme", "Medical limits change by tier", "4", "Travel cover levels", "Compare the four levels and medical limits."),
        A("Excess from £150 down to £50", "The excess falls as the tier rises", "£50", "Lowest excess", "See how the excess changes across the tiers."),
        A("Voyager travel cover, limits checked", "Four published levels", "Cover limits", "Travel cover checked", "Read the cover levels and medical limits."),
    ],
}


def hooks_for(slug: str) -> list[dict]:
    angles = HOOKS.get(slug) or []
    if len(angles) < 4:
        raise SystemExit(f"ERROR   {slug} needs at least 4 hand-written pin angles")
    for angle in angles:
        stat = (angle.get("stat") or "").strip()
        label = (angle.get("stat_label") or "").strip()
        if not stat or not label:
            raise SystemExit(f"ERROR   {slug} hero needs a figure and a label")
        if len(stat.split()) < 2 and not any(ch.isdigit() for ch in stat):
            raise SystemExit(f"ERROR   {slug} hero is a lone word: {stat}")
        if ", a " in label or label.endswith(", a month") or label.endswith(", a night"):
            raise SystemExit(f"ERROR   {slug} hero label has a stray comma: {label}")
        lead = angle["headline"].lower()
        if "cancellation fee" in lead or lead.startswith("fee"):
            raise SystemExit(f"ERROR   {slug} headline leads with a fee: {angle['headline']}")
    return angles
