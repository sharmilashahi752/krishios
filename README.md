# KrishiOS AI

**Know before you grow.** An AI-driven, multi-tenant agricultural SaaS platform for
commercial vegetable farms in Nepal: crop portfolio optimization, financial risk
analysis, seed-to-sale farm management, leaf disease detection and a farm-aware
AI assistant.

Final-year project, B.Tech IT, Lumbini Technological University.

## The six modules

| Module | What it does | Where |
| --- | --- | --- |
| **Krishi Decide** | Filters unsuitable crops, then a linear program (SciPy HiGHS) allocates land within land, budget, water, labour, irrigated land and a largest share per crop. It offers three crop mixes: highest expected profit, balanced, and safer, where financial risk is measured on 500 simulated seasons and the safer goals raise CVaR (the average profit of the worst 10% of seasons), still as one linear program. Each mix shows its bad-season profit and chance of loss. Shows binding limits and shadow prices. | `backend/planner/optimizer.py`, `services.py` |
| **Krishi Finance** | Investment and ROI, price/yield/cost what-if sliders, break-even (how far prices or yields can fall), a ±20% sensitivity (tornado) chart, a 5,000-run Monte Carlo simulation (chance of loss, P10/P50/P90, expected shortfall) and budget vs spent per crop. Money owed (udharo): sales and purchases on credit, by buyer and shop with how many days old, cash actually received, and "mark fully paid". Fertiliser or seed bought for the whole farm and then used on a crop is charged to that crop at its purchase price (oldest stock first), so crop profit is real and the farm total does not change. A sale cannot be larger than the harvest not yet sold, and a payment cannot be larger than the bill. Expenses and sales download as CSV. Loans: lender, yearly simple interest worked out day by day, repayments that pay interest first, what is owed now and due dates; borrowed money is cash but never income, and interest is a farm cost. Subsidies, grants and insurance claims count as farm income, not crop sales. | `backend/planner/finance.py`, `backend/diary/reports.py` |
| **Krishi Manage** | Plan approval creates crop cycles and tasks; daily log, tasks and workforce, inventory, expenses, harvests and sales. | `backend/diary` |
| **Krishi Vision** | Upload a leaf photo; a MobileNetV3 model (PyTorch, TorchScript, temperature-calibrated) predicts the disease. Photo quality checks, a confidence threshold, a top-1/top-2 margin and a crop-match check decide whether the answer is shown as confident or "inspect further". Farm feedback (right / wrong) is stored for retraining. | `backend/vision`, `ml/` |
| **Krishi Copilot** | Retrieval-augmented assistant: Gemini with function calling over read-only farm tools (tasks, expenses, profitability, budget, stock, sales, disease checks) and hybrid search (vector + BM25) over shared and private documents, with citations. It can *propose* a task or expense; nothing is saved until the user presses Confirm. | `backend/copilot` |
| **Krishi Analytics** | Season-by-season planned vs actual profit, crop ranking by profit per hectare, yield per hectare vs plan, monthly cash flow and running balance, expense breakdown, and plain-language lessons for the next plan. | `backend/analytics` |

**Weather.** Each farm gets a seven-day forecast for its district and warnings for
the crops it is growing: heavy rain, cold nights, late blight weather (Hutton
Criteria), heat, dry weeks, dry calm days, and tasks such as fertilizer or harvest
that fall on a rainy day. The limits are in `backend/weather/services.py` and still
need an agronomist's review. The same page estimates how much to water each growing
crop in the coming week with the FAO-56 crop coefficient method
(`backend/weather/irrigation.py`). The coefficients are FAO's published values, not
measured in Nepal, and the app does not know how wet the soil is. Forecasts come from [Open-Meteo](https://open-meteo.com/)
without a key. Its free service is **for non-commercial use only** and must be
credited; a paid KrishiOS needs a paid plan or another source. Only the position of
the district headquarters is sent.

**Price swings.** The planner's risk figures assume that prices move about 20%. With at least three years to compare
in the saved Kalimati prices, a crop's own swing is measured instead (`backend/crops/swings.py`): how far a month's
price was from the same month a year before. Older prices can be loaded with
`python manage.py load_price_history <file.csv>`
(`--undo` takes them away again); none are included in the repository. Open Data Nepal has 2013 to 2023 under CC BY 4.0
according to its website (opendatanepal.com, "Kalimati Tarkari Dataset"), so its name must be shown when it is used.

**Best months to sell.** From the same prices (at least four years), `backend/crops/seasons.py` works out how
much dearer or cheaper each month usually is than the twelve months around it. The Market prices page and
Copilot show it. The planner can move today's Kalimati price to the month of the last harvest, but only for
crops where that would have been nearer the truth: each past year is guessed from the years before it. Over
2 to 4 months the typical error was 32% with today's price and 14% moved for potato, 55% and 37% for cabbage,
41% and 30% for cauliflower, 34% and 30% for tomato. For cucumber it was worse (31% and 38%), so its price is
not moved. The crop rotation planner can do the same for every season; there it is off until the farmer picks it,
because it takes the crop's price as the average of the year, and a price typed for one season already has the season in it.

**Market prices.** Daily Kalimati wholesale prices for the planned crops, by variety,
next to the farm's own break-even and last sale price (owners and managers only). The
market's public address gives only the current day, so KrishiOS saves each day it sees
and the chart grows from there. A day is saved when someone opens the page or the
dashboard; for a complete history run `python manage.py fetch_market_prices` daily. The crop
planner can fill its prices from today's list, times the share the farmer receives
(50% to start with, a rough figure to replace with the farm's own).

**Price alerts.** On the Market prices page a farm chooses a crop and a price, to hear when the Kalimati average rises or falls to it
(`backend/advisor/prices.py`). They are checked when new prices arrive, so on a server `fetch_market_prices` must run daily. Told at
most once a week.

**Farm advisor and notifications.** The dashboard lists what needs attention on the farm:
disease found while the weather helps it spread, frost, heavy rain, low stock, overdue
tasks and loans, buyers who owe money, harvests that are due, and stock that is unsold while
the Kalimati price is up. These come from fixed rules (`backend/advisor/signals.py`), not from
the AI, so they also work offline. One press adds the matching task. "Write today's plan" asks
Gemini to put them in order, using only those facts and cited guides (`brief.py`). The bell shows
new alerts, new tasks and plan messages. `python manage.py send_alerts` creates the alerts;
run it daily.

**Alerts while KrishiOS is closed.** Under My account a person can switch on alerts for the phone or computer
in use (Web Push, `backend/advisor/push.py`). It is free and needs no account. The text is encrypted for that
device and shows on its lock screen, so it says only what kind of thing needs attention and on which farm:
no amounts, names or crops. Phones need the https address of the online site; an iPhone also needs KrishiOS on
its home screen. Set `PUSH_CONTACT` online, because Apple asks for a contact.

**Disease warnings from nearby farms.** An owner can join on the Disease check page. Joined businesses then see how
many other joined farms in their district photographed a crop disease in the last 14 days, once at least two did
(`backend/vision/nearby.py`). It never says which farm, who, or shows a photo, and who does not share sees nothing.
The advisor warns farms that grow the crop. 14 days and two farms are our own choices.

**Workers and wages.** Owners and managers list the people who work for a daily wage and tick who worked on which day and
crop (half days too). Each day is also a labour expense on credit, so crop profit, the reports and "Money owed" count it
without a second set of books. A payment fills the oldest days first and can never be more than what is owed; a new wage
does not change days already recorded (`backend/diary/wages.py`). KrishiOS only records payments, it sends no money.

**Soil tests and fertiliser.** The numbers of a soil laboratory are kept for each field as the laboratory wrote them,
without a verdict. The calculator turns a dose of N, P₂O₅ and K₂O from a soil test or technician into kilograms and 50 kg bags of
DAP, urea and potash for a field (`frontend/src/lib/fertilizer.ts`). The dose of the newest soil test fills it in with
one press. It suggests no dose itself, because we found no official Nepali figures for all five crops.

**Measuring a field.** In the form of a field, "Measure by walking" works out the area from the phone's GPS at each corner
(`frontend/src/lib/geo.ts`). It shows between which two areas the true one probably lies, says when a field is too small for GPS, and
refuses a corner the phone is not sure of within 25 m. The positions stay on the phone; only the area is saved. Tested with made-up
positions; not walked on a real field yet. Phones give a position only to an https website.

**Soil moisture sensors.** A small board in the field (for example an ESP32 with a capacitive sensor) posts its reading to
`sensor-reading/` with its own secret key; only a hash of the key is kept (`backend/farms/sensors.py`). The farmer marks one reading as dry
and one as just watered, and the percentage lies between them; it is not a laboratory's water content. The limit for watering is the
farmer's own. Below it the farm is told at once, and with a fresh reading the sensor is trusted over the weather estimate. Readings
are kept for 400 days, at most one each five minutes. The program for the board (`frontend/src/lib/sensorSketch.ts`) has not been run on a
real board yet; the tests play the part of the board. The program does not check the website's certificate.

**Two-step sign-in.** Anyone can switch it on under My account: after the password, a six-digit code from an authenticator
app (RFC 6238, `backend/accounts/two_step.py`). The key is stored encrypted, a code never works twice, eight recovery codes
help when the phone is lost, a password reset does not go around it, and `/admin/` asks for the code too. A platform admin,
or `python manage.py two_step_off <username>` on the server, helps someone who lost everything.

**Photo of a soil report.** AI copies the numbers of a laboratory's report into the soil test form, for the person to check
(`backend/farms/soil_report.py`). Units are handled in code: P becomes P2O5 and K becomes K2O, and a value that is not in kg per
hectare is left empty and said to be so. Measured with the backup Gemini model on 25 photos drawn from 10 made-up reports: 24
completely right, 206 of 207 numbers right, and the one misread digit came without a warning. Real reports were not measured.

**Expenses, harvests and sales from Excel.** A CSV file is read in the browser (`frontend/src/lib/importRecords.ts`); only the ticked rows go to the server,
at most 500, all or none. Dates may be year first, day/month, month/day (told apart by a day above 12 in the file) or Bikram Sambat.
A row whose date, crop, quantity or amount is not clear is listed and not saved; so is a sale whose price times quantity is not the total in the file. `.xlsx` files must first be saved as CSV.

**Numbers in Copilot's answers.** Totals, profit, land units and plant counts are worked out in code and given to the model. Every
number of 32 or more in its answer is then looked up in the records, the guides and the question (`backend/copilot/number_check.py`).
If one is missing there, the model is asked once more; if it stays, the answer says which number to check. Smaller numbers, and a
right number put beside the wrong name, are not caught.

**Harvest forecast.** For each growing crop: what was picked, plus what the farm's own finished seasons gave after this day of
the crop (`backend/diary/forecast.py`). Without a finished season it shows the plan and says so. The orders page and Copilot use
the same figure. It is simple arithmetic, not a trained model, and its accuracy has not been measured on real farms.

**Season review.** For each crop season: planned against actual, and the difference in profit split exactly into harvest, unsold
crop, price and cost (`backend/advisor/season.py`). AI then writes what went well, what reduced the profit and what to do next
time, from those figures, the farm's own earlier seasons, the usual price months and the farming guides. The app looks up every
number the AI wrote and names the ones that are not in the records. Tried on demo seasons only, not on a real farm's.

**Orders from buyers.** Write down what a buyer asked for, also before the harvest. Each delivery is saved as an ordinary sale,
the rest stays open, and the farm hears when an order is due or late, or when more is promised than is in store and still
planned (`backend/diary/orders.py`).

**Photo of a shop bill.** Gemini copies the lines of a bill (`backend/diary/bill.py`); Bikram Sambat dates, discounts, VAT and
the sum are worked out and checked in code, and the person corrects the lines before anything is saved. The photo is not
kept, and one reading uses one AI question. On 30 made-up bills (`ml/make_test_bills.cjs`, drawn by a computer, in English,
Nepali and handwriting-like fonts, some tilted, dark or blurred) every number was right on 29, and the one with a wrong
number was flagged because its lines did not add up. Real handwriting is harder and has not been measured.

**Photo of a notebook page (khata).** Gemini copies the lines (`backend/diary/notebook.py`); the code completes a date without a
year from the page, gives a line without a date the one above it, and leaves out money received and lines that are already saved
until the person ticks them. On 20 made-up pages (`ml/make_test_notebooks.cjs`, drawn by a computer in handwriting-like fonts and
Nepali print, half of them tilted, dark or blurred) all 112 amounts were right and 105 of 112 dates; the wrong dates were on two tilted pages
where a line had no date, and one of those came without a warning. The date rules were improved on these same pages, and real
handwriting is harder and has not been measured.

**Farm statement and all farms together.** `/statement` prints income, costs, interest and loans between two dates, by
default the Nepali fiscal year, for a bank or cooperative (`backend/diary/statement.py`). A business with two or more farms
sees them side by side under My farms.

**Waiting days and the page for buyers.** A pesticide in the inventory can hold the waiting days from its label. When it
is used on a crop, KrishiOS says until when not to pick it (`backend/diary/safety.py`). For any harvest an owner or
manager can make a public page with a QR code: farm, district, crop, dates and the pesticides used, with "waited long
enough", "picked too early" or "not recorded". It has no money, amounts or names of people, says that nobody has checked
the records, and can be closed again. The QR code is made in `frontend/src/lib/qr.ts` without an outside service.

**Staying signed in.** The website keeps a 15-minute access key in memory only. The 7-day refresh key is in
an HttpOnly, SameSite=Strict cookie (Secure when online) that scripts on the page cannot read
(`backend/accounts/session.py`). Signing out cancels the refresh key on the server; an access key already
handed out works until its 15 minutes are over. Sign-in requests from another website's page are refused.
Online, the website and the API must share one domain, as in the Caddyfile.

**Without internet.** In the built website (not `next dev`) a service worker (`frontend/public/sw.js`) keeps the
farm, tasks, daily log, harvest, expense, weather and disease check pages, and the browser keeps the last copy of their lists without money
fields until sign-out. New daily logs, harvests, sales, expenses, task updates and leaf photos (in IndexedDB) wait on the phone (`src/lib/offline.ts`) and
are sent when the server answers again. Each carries its own number, so a record whose answer got lost is not
saved twice. Lists of money and everything else need internet, and so does the answer about a leaf. Phones need HTTPS for this.

**Crop rotation.** The rotation page plans the next 3 or 6 seasons together, field by field, with a
mixed-integer linear programme (`backend/planner/rotation.py`). A field grows one plant family per season
and the family stays away for 1 or 2 seasons; what grew there before counts. The page also shows how much
expected profit rotation costs. It does not count harvest lost to soil disease, and with 2 seasons of rest
a family can come back after one year, sooner than the 2-3 years the guides advise. Each season can be
saved as a draft plan; approving it creates one crop cycle per field.

**Change log.** Edits made on the farm pages keep the old and the new value, shown on the People page.
Changes made in the Django admin are not in it.

**Following a sick crop.** After a sick leaf photo, one press adds two tasks: check the plants today and
take a new photo in 5 days. The advisor asks for that photo if nobody took it, and says when the newest
photo looks healthy, without calling the crop cured. The farm's own correction of a result counts
instead of the model's answer. The 5 days are a choice, not from a guide.

**The planner learns from the farm.** For each crop with finished seasons in the last three years, the
planner shows the farm's own yield, price and cost next to the KrishiOS figure, and can mix them: one
season counts half, two count two thirds, three count three quarters (`own_figures` in
`backend/analytics/services.py`). These weights are a choice, not measured. Results more than 50% away
from the KrishiOS figure are marked, so the farmer checks the records first.

**Second opinion on a leaf photo.** On real field photos our own model is often unsure. A button then
asks Gemini to look too (`backend/vision/second_opinion.py`); Gemini is not told our answer. Only that
button sends a photo to Google, without its place and time. Measured on 58 PlantDoc field photos with
the smaller Gemini model (`ml/test_second_opinion.py`, answers in `ml/second_opinion_results.json`):

| | Our model right | Gemini right |
| --- | --- | --- |
| All 58 photos | 53% | 60% |
| 41 photos where our model was unsure | 49% | 56% |
| Same answer from both (27 photos) | 81% | 81% |
| Different answers (31 photos) | 29% | 42% |

The sample is small, and PlantDoc is public, so Gemini may have seen these photos in training.

**Records by talking.** Tell Copilot "sold 40 kg cabbage to Ram at 60, he paid 1000", in English or
Nepali, typed or spoken, and it fills in the sale. It can do harvests, sales, expenses, daily work,
stock and tasks (`backend/copilot/records.py`). Each record is checked with the same rules as the
app's own forms, shown in full, and saved only when the person presses Confirm. This needs Gemini.
The microphone uses the browser's own speech recognition (Chrome sends the sound to Google) and is
hidden in browsers without it.

**Plans and payments.** Free, Grower and Business limit farms, people, documents, AI questions
and leaf photos. A new account gets 30 days of Grower. A limit only stops adding: every record
can still be read, and Copilot answers offline when the AI questions are used up. Owners pay by
eSewa, Khalti, bank or cash outside KrishiOS and send the transaction code; a platform admin
checks it and approves. KrishiOS does not take money itself. Prices, limits and payment details
are changed on the Platform admin page. The starting prices are placeholders (`backend/billing`).

**Leaving.** An owner can download every record as a ZIP of CSV tables, photos and documents, or
delete the business; anyone can delete their own account (`backend/accounts/export.py`). The
`/privacy` page says what is kept and what goes to Google: keep it true when the code changes.

**Roles and tenants.** Every farm business is an organization (tenant). Owner:
everything including people. Manager: plans, money, records, reports, knowledge
base. Worker: sees tasks, logs activities, harvests and leaf photos, cannot see
money (this also applies inside Copilot's tools). Super admin (Django `is_staff`):
platform admin page, crop data, disease library and the shared knowledge base.
Every API request, photo download and Copilot tool call is checked against the
user's organization, so Ram can never see Sita's farm. Changes go into an audit log.
All businesses share one database; each private record leads to one organization, and
the server filters by it (`farms/scoping.py`, `farms/filters.py`).

One person can belong to several businesses, with a separate role in each. Someone who
already has an account is invited and joins only if they accept; until then the business
sees nothing but the username it typed. An account made by a farm owner must get its own
password before it can join a second business, because that owner knows the first one.
The **My account** page creates, renames and leaves businesses and changes the password
(which signs out other devices). A business always keeps at least one owner.

**Forgotten passwords** need no email. The farm owner makes a one-time code for a worker or
manager on the People page; a platform admin makes one for a farm owner. The code works once,
for 24 hours and five tries. An owner cannot make one for someone who also belongs to, or is
invited to, another business (`accounts/password_reset.py`).

## Run it on your computer

You need **Python 3.11+** and **Node.js 20+**.

### 1. Backend (Django REST Framework)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt   # the versions it was tested with
python manage.py migrate
python manage.py seed_demo        # demo farm, two seasons of records, disease library, knowledge base
python manage.py runserver        # http://localhost:8000
```

Demo logins (password `krishios-demo-2026`): `sita` owner, `gita` manager,
`ram` worker, `admin` platform admin (also for http://localhost:8000/admin).

For a clean start: `python manage.py seed_crops`, `seed_diseases`,
`seed_knowledge` and `createsuperuser` instead of `seed_demo`.

### 2. Frontend (Next.js + TypeScript + Tailwind)

```bash
cd frontend
npm install
npm run dev                       # http://localhost:3000
```

The API address defaults to `http://localhost:8000/api`; set
`NEXT_PUBLIC_API_URL` in `frontend/.env.local` to change it.

The **English / नेपाली** switch is at the top right of every page. Nepali text lives in
`frontend/src/lib/i18n`: `ne.ts` for the UI, `ne-server.ts` for text the API sends.
The Nepali version shows and asks for dates in Bikram Sambat; the database and API
keep AD dates. The calendar table covers B.S. 2070 to 2087 (`bs.ts` and
`backend/config/bikram_sambat.py`); dates outside it are shown in AD.

### 3. Turn on the AI features

**Krishi Copilot (Gemini).** Get a free key at https://aistudio.google.com/apikey
and put it in `backend/.env`:

```
GEMINI_API_KEY=your-key
```

Restart Django, then on the Knowledge base page press the refresh icon on each
document (or run `python manage.py seed_knowledge` again) to build vector
embeddings. Without a key, Copilot runs in **offline mode**: it still answers
from your records and quotes the best matching sentences from the documents,
and says so.

**Krishi Vision (PyTorch).** Train the model on Google Colab with
`ml/KrishiVision_training.ipynb` (uses `ml/train_disease_model.py` and the
PlantVillage dataset), then put `disease_model.pt` and `labels.json` into
`backend/ml_models/` and install PyTorch:

```bash
pip install -r requirements-ai.txt --index-url https://download.pytorch.org/whl/cpu
```

Without a model, photos are still stored and quality-checked, and the page says
the model is not installed instead of guessing. PlantVillage photos have plain
backgrounds, and field photos are much harder. The first model (lab photos
only) was right on 25% of 942 PlantDoc field photos (tomato and potato, CC BY 4.0).
The next model, `mnv3-field-20261221`, was also trained on 560 PlantDoc
photos (`ml/make_field_split.py`): 51% right on 375 field photos it never saw.

The installed model, `mnv3-5crops-20261222`, covers all five crops. Cabbage
(205 photos, Sunyani Technical University, Ghana), cauliflower and cucumber
(about 1,600 photos each, Rashid et al. 2024, Bangladesh) come from Mendeley
Data, CC BY 4.0. `ml/make_dataset_v3.py` splits the field photos into train,
a "cal" part and test, keeping near-duplicates on one side. The farmer chooses
the crop, so only that crop's diseases are compared, and each crop has its own
cut-off for a confident answer. `ml/choose_rule.py` chose the cut-offs on the cal photos only
(lowest cut-off at which 9 in 10 confident answers were right there). Measured once afterwards on
the same 375 PlantDoc test photos: 55% right, 31% answered as confident, 75% of
those right. Confident wrong answers fell from 21% of photos to 8%; the rest
are "not sure, inspect further". Cauliflower and cucumber test photos were 100%
right, but they come from the same farms and sessions as the training photos,
so real Nepali fields will be harder. Cabbage has too few photos: the model is
never confident on it. Results: `ml/field_test_v3.json`. Still not reliable
enough to trust on a farm without an expert.

### 4. PostgreSQL + pgvector (recommended for deployment)

With Docker: `docker compose up -d` starts PostgreSQL 16 with pgvector. Copy
`.env.example` to `backend/.env` (it sets `POSTGRES_DB`) and run
`python manage.py migrate`. If the PostgreSQL server has the `vector`
extension, chunk embeddings are stored in a `vector(768)` column with an HNSW
index and searched with `<=>` (cosine distance). On a server without the
extension, or on SQLite, the same code stores embeddings as text and searches
with NumPy. Decide before the first `migrate`; the column type is fixed then.

### 5. Put it online

You need a server with Docker (4 GB of memory is a sensible start, because of PyTorch) and a domain name that points at it.

1. Copy the project to the server, and `disease_model.pt` into `backend/ml_models/` (it is not in git).
2. Copy `.env.prod.example` to `.env.prod` and fill it in.
3. `docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build`
4. Once: put `docker compose --env-file .env.prod -f docker-compose.prod.yml exec backend python manage.py`
   in front of `seed_crops`, `seed_diseases`, `seed_knowledge` and `createsuperuser`. Do not run
   `seed_demo` there: its passwords are public.
5. Sign in as the superuser, open Platform admin, and set the prices and payment details.

It starts PostgreSQL, Redis, Django, Next.js, a job that saves market prices and sends alerts four
times a day, and Caddy, which gets the HTTPS certificate. A `backup` service saves
the database and the uploads to `./backups` every night and keeps 14 days; copy that folder to another place too.
The Django settings for a public server were tested on their own; **the Docker files have not been run
yet**, because the development computer has no Docker.

Before real farms pay: Open-Meteo's free service is for non-commercial use only, and a paid Gemini
key is needed for private farm data and larger limits.

### Security

- After 10 wrong passwords for a username from one address, that pair waits 15 minutes, on the website and on
  `/admin/` (`accounts/signin_limit.py`). Guessing from very many addresses at once is not stopped by this.
- The pages may only load from and send to KrishiOS itself (Content-Security-Policy in `next.config.ts`).
- Photos above 64 megapixels are refused, because a small file can unpack to gigabytes.
- On 2026-12-23 `npm audit` found nothing. OSV listed Pillow 13.0.0 (a part KrishiOS does not use) and
  filelock below 4.3.0 (used by PyTorch; needs an account on the same computer). Check again before going online.
- This was a check by the developers, not by an outside security expert.

### Problems

Server errors, failed jobs and pages that break are listed for platform admins under Platform admin, Problems
(`backend/accounts/problems.py`). Only the kind of error and its place are kept, not who had it or what they typed.

### Backups

`python manage.py backup` writes one ZIP with the database and the uploaded files to `backend/backups`
(or `--to` another folder, or `BACKUP_DIR`), reads it again to check it, and keeps the newest 14.
`python manage.py restore_backup <file>` checks a backup; with `--yes` it replaces the current data after
saving it first. Stop KrishiOS before restoring. `backend/.env` is not in the backup. Works with SQLite and,
when `pg_dump` is installed (`PG_BIN` names its folder), with PostgreSQL.

## Tests

All server tests also passed on PostgreSQL 18 on 2026-12-26 (without pgvector). For a farm with 6,000 expenses and 3,000 each of
harvests, sales, work days, tasks and daily logs, beside 300 other businesses, each page's data was ready in under 1.5 seconds
on one laptop.

An earlier check, on PostgreSQL 16 on 2026-12-23: with 300 made-up businesses in it, a farm
with 3,000 expenses, tasks and daily logs each got every page's data in under 0.7 seconds. With 100 people at
once, each pressing something every few seconds, half of the answers came within 0.6 seconds and 95% within
1.4 seconds; at most 2 of about 1,000 requests were refused, and no record was saved twice although each was
sent three times. With 200 people the test server refused about a fifth of the requests. That was one laptop
running two of Django's development servers; the real server program has not been tested.

Repeated on 2026-12-26 on PostgreSQL 18 with two processes of eight threads each, as in the Dockerfile: 100 people got half of the
answers within 0.13 seconds and 95% within 0.65, 200 people within 1.7 and 2.2 seconds. None was refused or saved twice. Keeping the
database connections open (`CONN_MAX_AGE`) made the difference: without it, 100 people waited about four times as long. Gunicorn itself was not
tested, because it does not run on Windows.


`backend/tests/test_real_use.py` holds the mistakes and misuse found by using the app as an
owner, a worker and a stranger, such as deleting a crop with sales or repaying a loan twice.

```bash
cd backend
pytest
```

346 tests: the optimizer against hand-solved problems and 20 random problems;
tenant isolation (`test_tenants.py` tries every private API address, action and link field
as another business, and fails if a new address is not covered); role permissions; a full season from plan to sale; Finance
(break-even maths, deterministic Monte Carlo, endpoints and roles); Analytics
and dashboards (workers never get money figures); Vision (honest no-model
result, private photo access, feedback roles, quality checks); Copilot (hybrid
search, private documents, offline answers from records, worker money refusal,
private chats, confirm-before-save actions); Weather (districts, warning limits,
cached forecast during an outage, access); Market prices (crop matching, outages,
money hidden from workers); money records (credit both ways, stock used on crops, totals that agree on every page, loan interest and repayments, subsidies).

**Screen tests (Playwright).** After `next build`, stop your own backend on
port 8000, then:

```bash
cd frontend
npm run test:e2e
```

To leave your own copy running, set `E2E_API_PORT=8010` and `E2E_WEB_PORT=3110` first.

They start a fresh copy of the demo farm (`backend/e2e.sqlite3`, made by
`manage.py e2e_server`; your own database is not touched) and the built site on
port 3100, and drive Microsoft Edge. 68 tests: a wrong password is refused; the
owner sees the season totals; the worker sees no money and no Expenses page; the
planner finds a plan; Copilot answers from the records in offline mode; the app
switches to Nepali; an invited person joins a second business and the two stay apart;
a worker with a forgotten password gets a code from the owner; the advisor adds a task; a new farm
is guided, tries a plan, pays and is approved; an owner downloads the records and deletes the business.

## API overview

All under `/api/`, JWT auth (`POST /api/auth/token/`).

- `auth/register/`, `auth/me/`, `auth/password/`, `auth/reset-password/`, `auth/two-step/`, `organizations/` (+ `members/`, `invitations/`, `leave/`, `audit-log/`), `invitations/` (+ `accept/`, `decline/`), `dashboard/`
- `price-alerts/`
- `farms/` (+ `summary/`, `report/?plan=`, `money/`, `statement/?from=&to=`, `read-bill/`, `save-bill/`, `read-notebook/`, `import/<expenses, harvests or sales>/`, `work/`, `analytics/`, `weather/`, `market/`), `fields/`, `soil-tests/`, `sensors/` (+ `key/`, `readings/`), `sensor-reading/` (for the boards), `labourers/` (+ `pay/`), `work-days/`, `land-units/`, `districts/`
- `crops/`, `task-templates/`, `market-prices/`, `diseases/`
- `plans/` (`preview/`, `approve/`, `archive/`, `finance/`, `simulate/`)
- `cycles/`, `tasks/`, `activities/`, `expenses/`, `loans/`, `loan-repayments/`, `other-income/`, `inventory/`, `stock-movements/`, `harvests/`, `sales/`
- `inspections/` (+ `image/`, `feedback/`), `vision/status/`
- `knowledge/` (+ `chunks/`, `reindex/`), `conversations/` (+ `ask/`, `actions/<msg>/<id>/`), `copilot/status/`, `copilot/search/`
- `plans/rotation/` (several seasons together), `farms/<id>/own-figures/`, `farms/<id>/advisor/`, `farms/<id>/brief/`, `notifications/` (+ `read/`)
- `billing/tiers/` (public), `billing/<business>/` (+ `payments/`), `organizations/<id>/export/`, `health/`
- `admin/stats/`, `admin/reset-code/`, `admin/growth/`, `admin/billing/` (+ `payments/`, `tiers/`, `settings/`, `organizations/`) (platform admins)

## Project layout

```
backend/   Django project (config/) and apps:
           accounts, farms, crops, planner (Decide + Finance), diary (Manage),
           analytics, vision, copilot, weather, advisor, billing
           ml_models/  trained disease model goes here
frontend/  Next.js app router pages under src/app, shared UI in src/components
ml/        disease model training script and Colab notebook
docker-compose.yml  PostgreSQL + pgvector for development
docker-compose.prod.yml, Caddyfile  the whole site on one server
```

> **Crop figures.** Yield, farm-gate price and cost per hectare come from the
> Bagmati Province vegetable production cost survey (DoAD, 2019) and, for
> cabbage, MoALD *Statistical Information on Nepalese Agriculture 2081/82* and
> Kalimati prices; sources are listed in `backend/crops/management/commands/seed_crops.py`.
> Water, labour and duration are still estimates. All crops stay marked
> "not reviewed" until an agronomist checks them, and the starter documents are
> general guidance. Four Copilot guides (tomato; cucumber and gourds; cauliflower
> and cabbage; compost and homemade bio-pesticides) are summaries, with page
> numbers, of the Government of Nepal *Vegetable Farming Techniques Manual*
> (DADO Gorkha and Sindhupalchok with JICA, 2016) and CABI's *Discovery Learning
> Manual for Cabbage Pest Management* (2001). They were written by Claude and are
> not reviewed by an agronomist; chemical sprays are named only with a reminder to
> check current registration in Nepal. Ten test questions on them are in
> `copilot/evaluation/questions.json` (31–40), answers in `results_v3.json`. Adjust both with expert review and farmer records before
> using any result.
