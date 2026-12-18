from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pptx import Presentation
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "FitPluse-Report-Assets"
ASSETS.mkdir(exist_ok=True)
PPT_SOURCE = ROOT / "FitPluse-Website-Overview.pptx"
DOCX_PATH = ROOT / "FitPluse-Project-Report.docx"
PDF_PATH = ROOT / "FitPluse-Project-Report.pdf"

BG = "0C100D"
PANEL = "141D16"
LIME = "C5F36D"
WHITE = "F4F5EF"
MUTED = "A0AA9C"

CHAPTERS = [
("Project and Requirements", "README.md, app.py, templates/index.html", "FitPluse is a browser-based fitness website that combines member tracking, nutrition guidance, membership, and administration.", [
("Executive Summary", "The product combines registration, workout logs, fitness profiles, weight progress, nutrition tools, attendance, membership, and admin records. Flask renders the pages and MongoDB persists user-specific information.", "The feature set is locally demonstrable; live payment still requires Razorpay credentials."),
("Report Guide and Page Map", "Pages 2-12 cover project and requirements; 13-23 architecture and data; 24-34 security; 35-45 dashboard and attendance; 46-56 fitness tools; 57-67 nutrition; 68-78 membership; 79-89 administration and QA; 90-100 operations and appendices.", "Each topic begins on a new page. Diagrams are embedded with their related topics."),
("Project Background", "FitPluse addresses the everyday need to record workouts, goals, hydration, nutrition, and progress without splitting those tasks across unrelated tools. Its current form is a Flask website rather than a native mobile application.", "Responsive styles support browser use at desktop and mobile widths."),
("Problem Statement", "Fitness records are often spread across notes and separate tools. Members need a consistent place to enter activity and review current progress, while administrators need a manageable view of users and plans.", "The system organizes personal records around authenticated accounts."),
("Project Objectives", "The objectives are to provide account access, a personalized dashboard, workout and weight history, general diet guidance, daily food totals, login attendance, and administrative maintenance.", "Each objective maps to a route, template, or calculation utility in the repository."),
("Project Scope", "Included modules cover authentication, profile, workouts, BMI, calorie estimates, water, diet plans, food logs, weight progress, attendance, membership checkout, and admin pages.", "Public hosting, production database credentials, and live payment credentials remain deployment prerequisites."),
("Stakeholders", "Stakeholders include members, gym administrators, the gym operator, and the hosting operator. Members own their fitness records; administrators curate records; operators maintain availability and secrets.", "Member and admin route decorators implement distinct access boundaries."),
("Member Persona", "A member wants fast data entry, a readable dashboard, and access to routines without needing technical knowledge. Common actions include logging an exercise, updating a goal, or checking daily progress.", "The dashboard collects these actions in one website view."),
("Administrator Persona", "An administrator needs visibility into account totals and manageable lists for users, workouts, and diet plans. Admin workflows emphasize record order, readable columns, and explicit actions.", "Admin routes are restricted to sessions with the admin role."),
("Functional Requirements", "Members can register, log in, update profiles, record workouts, review history, calculate BMI, track water, choose a diet goal, log food, view progress, and inspect attendance.", "Admins can inspect and manage user, workout, and diet records."),
("Non-functional Requirements", "The website should validate input, isolate user data, remain usable at common viewport sizes, respond clearly to errors, and keep secret configuration outside source control.", "Production mode adds required configuration checks, secure session settings, and security headers."),
]),
("Architecture and Data", "app.py, config.py, utils/, templates/base.html", "A browser request reaches Flask, passes route checks, reads or writes MongoDB through PyMongo, and returns HTML or JSON.", [
("Technology Stack", "The implementation uses Python, Flask, Jinja templates, MongoDB, PyMongo, Werkzeug, ReportLab, QRCode, Razorpay's SDK, Chart.js, and Waitress in production mode on Windows.", "Chart.js is loaded on the chart page; Waitress is used for Windows-compatible production serving."),
("Application Structure", "app.py owns routes and data access; config.py loads environment values; utils provides authentication, validation, and calculations; templates render page views; static holds CSS, JavaScript, and images.", "The current architecture is intentionally a small Flask application."),
("System Architecture", "The browser communicates with Flask routes; routes use auth and utility functions; PyMongo accesses MongoDB; Razorpay handles checkout; Jinja templates return the rendered interface.", "Only the server verifies the payment signature and captured status.", "diagram:architecture"),
("HTTP Request Lifecycle", "A request is matched to a Flask route. Authorization may redirect first; the route validates fields, uses the database, builds template context, and returns a response.", "Forms normally use POST then redirect to prevent accidental resubmission."),
("Route Catalogue", "Routes cover public pages, member tools, payment checkout/verification, and admin operations. Jinja url_for references named endpoints instead of hard-coding most paths.", "Protected routes return users to login when a valid session is absent."),
("Template Inheritance", "base.html defines shared document metadata, navigation, flash messages, page wrapper, footer, and script blocks. Feature pages extend this base and fill content blocks.", "Shared layout changes can therefore be applied consistently."),
("MongoDB Persistence", "MongoClient connects to the configured MongoDB database. Collections separate users, fitness profiles, workouts, water, weight, diets, food logs, attendance, goals, and memberships.", "Data uses BSON identifiers and UTC timestamps where applicable."),
("User and Profile Records", "User documents hold identity, password hash, role, and creation time. Fitness profiles hold body measurements, goal, activity level, demographic inputs, and calculated BMI information.", "Profile data influences dashboard and calorie-target displays."),
("Workout and Progress Records", "Workout documents store the user identifier and exercise details; weight-progress documents store user, weight, note, and timestamp.", "History helpers query by owner and order chronologically or newest-first as needed."),
("Food and Attendance Records", "Food entries are scoped by user and date and contain meal, item, servings, calories, protein, carbohydrates, and fat. Attendance is keyed by user and date.", "A unique attendance index prevents duplicate daily marks."),
("Indexes and Query Shape", "Database startup adds indexes for email uniqueness, per-user history, food and water dates, attendance pairs, and unique Razorpay order IDs.", "Indexes are aligned with the main filter keys used by member pages."),
]),
("Identity and Security", "utils/auth.py, utils/validators.py, config.py, app.py", "Authentication and authorization are applied at routes, while validation and environment configuration protect accounts and administrative workflows.", [
("Registration Flow", "Registration validates required fields, email shape, password length, and confirmation; it rejects existing emails, hashes the password, stores a user, and redirects to login.", "The original password is never stored in the user document."),
("Input Validation", "The validators module trims strings, checks a basic email pattern, and applies a minimum password length. Numeric routes also reject malformed or out-of-range values.", "Browser constraints are usability aids; server checks remain authoritative."),
("Password Hashing", "Werkzeug password hashing stores a derived password representation. During login, the submitted password is checked against the stored hash.", "The code no longer seeds a public admin/admin123 account."),
("Successful Login Flow", "After hash verification, the handler clears stale session state, sets user ID/role/name, records one attendance day, then redirects according to role.", "The attendance upsert is idempotent for a user/date pair.", "diagram:login"),
("Session Management", "Flask's signed session cookie carries a user ID and role marker. Logout clears the cookie-backed session data and redirects to login.", "Production uses a configured secret and secure cookie attributes."),
("Member Authorization", "The login_required decorator checks that a user identifier exists in the session before allowing access to member tools.", "A missing session causes a redirect rather than exposing member records."),
("Admin Authorization", "The admin_required decorator verifies both an authenticated user and the admin role before entering administrative handlers.", "The visible navigation is not the security boundary; server checks are."),
("Login Attendance Integrity", "Successful logins create a UTC date record using an upsert; a compound unique index covers user and date.", "Repeat logins on the same UTC day do not increment the attendance count."),
("Secure Cookies", "Production mode enables Secure, HttpOnly, and SameSite=Lax session cookies. Secure cookies require HTTPS in the public deployment.", "Local development may use HTTP without the Secure flag."),
("Security Headers", "Responses set nosniff, frame denial, referrer policy, and restricted browser permissions. Production adds HSTS for an HTTPS deployment.", "HSTS must only be enabled when HTTPS is correctly configured."),
("Production Configuration Guards", "APP_ENV=production requires SECRET_KEY, MONGO_URI, and TRUSTED_HOSTS, forces debug off, and fails fast on missing mandatory values.", "The guard was tested with temporary placeholder values."),
]),
("Dashboard and Attendance", "app.py dashboard route, templates/dashboard.html, static/css/style.css", "The dashboard combines user-specific fitness summaries, nutrition totals, membership state, and monthly login attendance.", [
("Dashboard Screenshot", "The dashboard presents a welcome panel, performance cards, nutrition totals, attendance, quick actions, and supporting fitness panels.", "The screenshot shows local demo data and is included for visual review.", "image:02-dashboard.png"),
("Welcome Panel", "The greeting includes the signed-in member name, workout count, membership QR or plan link, and profile action.", "The member QR is only rendered for an active, verified membership."),
("Performance Summary", "Workout total, current and best streaks, and BMI are loaded from records associated with the current account.", "Missing profiles are handled with defaults instead of missing template variables."),
("Secondary Fitness Cards", "Diet goal, today's water, achievement status, and fitness goal provide a compact snapshot of member activity and preferences.", "Each detailed workflow remains available from its own page."),
("Nutrition Dashboard", "Today's calories and macros are summed from food logs and displayed against an estimated calorie target.", "The Log Food action links directly back to the diet tracker."),
("Attendance Screenshot", "The monthly calendar uses brand green for recorded login days and displays the month plus attendance count.", "The image highlights the calendar and avoids exposing email fields.", "image:03-attendance-calendar.png"),
("Monthly Calendar Builder", "The helper determines month boundaries, loads that user's attendance dates, and creates a Monday-first grid including empty cells.", "Calendar records are separate from workout records."),
("Attendance States", "Attended, missed, future, and today states use different visual treatments. Today may be marked attended and the legend identifies recorded days.", "The count reflects distinct stored dates within the displayed month."),
("Date and Time Basis", "Attendance uses UTC date strings from the shared date helper, and calendar queries use the same string range.", "Timezone selection is a possible future improvement for globally distributed users."),
("Quick Actions", "The dashboard links to membership, workout entry/history, diet, BMI, progress, and hydration pages.", "The actions shorten common member navigation paths."),
("Responsive Dashboard", "Dashboard sections adapt to tablet and mobile widths. Browser smoke checks found no document-level overflow at the tested viewport sizes.", "This remains a responsive website, not a native application."),
]),
("Fitness and Progress Tools", "app.py workout/BMI/calorie/progress routes; utils/calculations.py", "Fitness tools capture exercise and measurement data, then provide simple calculations and history views for review over time.", [
("Workout Entry", "The workout route accepts exercise details, date/time, duration, and body weight when needed for estimates; valid submissions are stored for the current member.", "All records are owner-scoped."),
("Workout Input Checks", "Exercise names are checked, and duration/body weight must be positive numeric values before estimate and persistence.", "Invalid form submissions show feedback rather than a misleading success state."),
("Workout History", "The history page retrieves a member's records ordered by recent date and time, making recent sessions visible first.", "Delete actions use a validated object ID and current-user filter."),
("Workout Calendar", "A dedicated workout calendar marks dates with logged exercise records, distinct from the separate login-attendance calendar.", "A login mark means the member signed in; it does not mean a workout was completed."),
("Exercise Library", "The repository includes common exercises and a small searchable library with category and difficulty attributes.", "This list can be extended independently of the tracking schema."),
("BMI Calculation", "BMI uses kilograms divided by squared height in meters, with guards for missing values and invalid height.", "BMI is a screening estimate, not a diagnosis."),
("BMI Categories", "The calculation utility classifies values into underweight, normal weight, overweight, and obesity ranges.", "Users should discuss health interpretations with a professional."),
("Calories Burned Estimate", "An exercise-specific rate, duration, and body weight produce an approximate calories-burned value.", "Energy use varies by intensity and individual physiology, so the estimate is approximate."),
("Weight Progress Entry", "The progress route stores dated weights and optional notes, then calculates current/previous weight change and summary metrics.", "Profile weight is used as a fallback when no logged history exists."),
("Progress Chart", "Chart.js renders weight history as a responsive line chart. The library is loaded before chart initialization.", "The chart page requires the configured Chart.js CDN to load."),
("Streaks and Achievements", "Workout dates are deduplicated and ordered to derive current and best consecutive-day streaks; achievement labels are based on workout count.", "Login attendance and workout streaks measure different behaviors."),
]),
("Nutrition and Food Logging", "app.py diet route, templates/diet.html, utils/calculations.py", "The nutrition page chooses sample meal ideas by profile goal and allows members to log foods for automatic daily calorie and macro totals.", [
("Diet Page Screenshot", "The diet page combines goal selection, meal suggestions, daily calorie estimate, food-entry form, and intake totals.", "This is general guidance, not clinical nutrition advice.", "image:05-diet-plan.png"),
("Supported Fitness Goals", "Supported choices are Weight Loss, Weight Gain, Maintain Weight, Build Muscle, and General Fitness; the selected goal is saved to the profile.", "Changing the goal changes the rendered sample plan."),
("Weight-Loss Meal Ideas", "The weight-loss example emphasizes balanced meals, produce, protein, and a modest energy deficit rather than extreme restriction.", "Portions need to be adapted to a person's individual needs."),
("Weight-Gain Meal Ideas", "The weight-gain plan uses more energy-dense meals/snacks and encourages gradual gain with resistance training.", "The plan is separate from the weight-loss plan."),
("Maintenance and Muscle Goals", "Maintenance and muscle goals receive their own meals and guidance, including consistent activity, protein distribution, and recovery.", "Meal suggestions are examples rather than a prescribed diet."),
("Estimated Daily Calories", "The target estimate uses weight, height, age, a gender offset, activity multiplier, and goal adjustment, then rounds to a 50-kcal step.", "The target is labeled an estimate and has a lower bound."),
("Food Logging Flow", "A member enters the food, meal, servings, and label nutrition per serving; the route validates values and calculates totals.", "No external food database is used in the current build.", "diagram:food"),
("Serving Multiplication", "Each per-serving nutrient is multiplied by the number of servings before the entry is persisted.", "This removes manual arithmetic from daily totals."),
("Daily Macro Totals", "Calories, protein, carbohydrates, and fat are summed from that member's food records for the current date.", "The same totals feed the diet page and dashboard."),
("Calorie Progress", "A semantic progress bar shows logged calories toward the estimated target; remaining calories clamp at zero when intake exceeds the estimate.", "Progress remains readable with or without manually entered foods."),
("Nutrition Limitations", "Food nutrition depends on user-provided label values and meal suggestions are generic. The feature is not intended for diagnosis or treatment.", "A verified food database and dietitian review would be future enhancements."),
]),
("Membership and Payments", "app.py membership routes, membership templates, config.py", "Membership selection begins with transparent plans and proceeds through Razorpay Checkout; only verified captured payments activate the QR pass.", [
("Membership Plans Screenshot", "The page shows Monthly INR 1,500 and Yearly INR 12,000 plans with different included facilities.", "The local page currently shows payment setup required because keys are not configured.", "image:04-membership-plans.png"),
("Monthly Plan", "Monthly membership costs INR 1,500 and lists basic gym access plus workout/progress tracking for a 30-day period.", "The order amount is sent to Razorpay in paise."),
("Yearly Plan", "Yearly membership costs INR 12,000 and includes all facilities, trainer access, and workout/progress tracking for 365 days.", "Plan duration and feature list are defined centrally."),
("Order Creation", "The server validates plan ID, member session, existing membership, and payment configuration before requesting a Razorpay order.", "An internal order record begins in created state and has a short expiry."),
("Checkout Screen", "The checkout page summarizes the selected plan, opens Razorpay Checkout, and supplies order ID plus member prefill data.", "The QR remains locked when checkout is dismissed or payment fails."),
("Payment Verification", "The server validates Razorpay's signature against the order and secret before trusting payment response identifiers.", "Browser-side success is not sufficient to activate access.", "diagram:payment"),
("Captured Payment Checks", "The fetched payment must match the order, amount, INR currency, and captured status before membership persistence.", "The checks tie the entitlement to a verified transaction."),
("Active Membership Record", "A successful verification writes plan, paid amount, payment/order identifiers, status, start time, and expiry time.", "The membership lookup requires active status and future expiry."),
("Membership QR Payload", "The QR encodes the member, membership record, plan, and expiry date, and is generated only for an active paid record.", "A gym-side check should validate the pass status before granting entry."),
("Payment Failures and Expiry", "Orders that are missing, expired, unpaid, or invalid are rejected with an error response and do not produce a QR.", "Renewal, refunds, and grace-period policies are not implemented."),
("Payment Readiness", "Razorpay SDK and server-side checks are present, but project API keys are not configured. Live checkout was not tested.", "Add dashboard-issued test credentials, verify test capture, then set live keys privately."),
]),
("Administration and Quality", "app.py admin routes, templates/admin_*.html, browser smoke tests", "Admin pages provide database-backed overview and manageable user, workout, and plan records with role protection.", [
("Admin Overview", "The admin dashboard aggregates user, workout, diet-plan, active-user, and admin counts and links to record pages.", "These counts come from MongoDB, unlike the clearly labeled homepage sample preview."),
("All Users Records", "The users table shows name, email, role, created date, and View/Delete controls. Controls are grouped in a compact action row.", "Private user-list screenshots are intentionally excluded from this report."),
("Workout Records Layout", "Workout records use explicit five-column widths and an inner overflow container to keep User, Date, Exercise, Duration, and Actions in order.", "The page remains aligned with its outer record card."),
("Diet Records Screenshot", "The diet plan builder and saved plans share one page width; meal cells read both nested and flat record shapes.", "This prevents legacy nested records from appearing blank.", "image:06-admin-diet-records.png"),
("Diet Plan Builder", "Admins can add a goal and breakfast/lunch/dinner values. The saved plan contains compatibility fields and a nested plan object.", "A delete route removes a selected plan after validating its identifier."),
("Legacy Schema Compatibility", "Older diet documents may store meals under a plan subdocument, while newer records also store root-level meal keys.", "The admin view falls back between both shapes."),
("Admin Route Protection", "Admin pages use a role-checking decorator, while member routes use a login check.", "A hidden navigation link would not replace server-side authorization."),
("Desktop Route Audit", "A local browser smoke test covered 20 primary routes, checking HTTP response, page title, first heading, and document width.", "The audit is manual smoke coverage rather than a complete automated suite."),
("Mobile Layout Audit", "Dashboard, diet, membership, workout calendar, admin diet, and progress chart were checked at a 390-pixel viewport.", "No document-level overflow or broken page images appeared in those checks."),
("Chart Runtime Fix", "The progress chart originally instantiated Chart without loading Chart.js. The page now loads Chart.js before initialization.", "Browser verification confirmed a Chart instance was created."),
("Known QA Limits", "Browser and syntax checks do not replace payment-provider test transactions, load testing, security review, or deployment monitoring.", "Live Razorpay checkout remains unverified without account keys."),
]),
("Production and Appendices", "config.py, README.md, .env.example, requirements.txt", "Production preparation covers private environment configuration, Waitress serving, HTTPS, trusted hosts, and external setup dependencies.", [
("Local Development Setup", "The site runs in a Python environment with requirements installed, MongoDB available, and python app.py using the local development port.", "The local URL is not public hosting."),
("Environment Example", "The .env.example file documents app mode, secret, MongoDB, trusted hosts, admin bootstrap, Razorpay credentials, and port.", "The real .env is git-ignored and should remain private."),
("Production Configuration", "APP_ENV=production requires SECRET_KEY, MONGO_URI, and TRUSTED_HOSTS, disables debug, and enables secure cookies and security headers.", "Production guards were tested with temporary placeholder values."),
("Admin Bootstrap", "The public admin/admin123 seed was removed. Optional ADMIN_EMAIL and ADMIN_PASSWORD create an admin only when both values are configured.", "Existing databases may retain old accounts; rotate known credentials before public launch."),
("Waitress on Windows", "Production mode serves through Waitress on PORT, default 8000, while local development continues using Flask's server.", "Waitress is declared in requirements.txt and was installed in the local environment."),
("Production Request Path", "A public deployment should terminate HTTPS at the host/proxy and forward requests to Waitress, Flask, MongoDB, and configured payment services.", "TRUSTED_HOSTS restricts accepted hostnames.", "diagram:deployment"),
("HTTPS and HSTS", "Production responses add HSTS and secure cookies. This assumes TLS is correctly enabled at the hosting provider or reverse proxy.", "Do not enable HSTS on a domain that is not yet HTTPS-ready."),
("MongoDB Operations", "A production MongoDB URI should use an access-controlled database account and a managed backup/restore process.", "No cloud database provider or backup schedule is configured in the project."),
("Deployment Checklist", "Before launch: set env values, create a private admin, configure a production database/domain, install dependencies, enable HTTPS, and run application checks.", "Never commit secrets or place them in a presentation."),
("Future Roadmap", "Potential work includes verified payment webhooks, renewals/refunds, timezone-aware attendance, food database integration, automated regression tests, and audit history.", "Roadmap items are proposals, not existing features."),
("Glossary and Conclusion", "Flask handles web routes; MongoDB persists records; Jinja renders pages; Razorpay processes checkout; QR represents a verified member pass.", "FitPluse is locally demonstrable; public hosting and live payment still need owner configuration."),
]),
]

PAGE_VISUALS = {
    "Executive Summary": ("image", "01-homepage.png"),
    "System Architecture": ("diagram", "architecture"),
    "Successful Login Flow": ("diagram", "login"),
    "Dashboard Screenshot": ("image", "02-dashboard.png"),
    "Attendance Screenshot": ("image", "03-attendance-calendar.png"),
    "Food Logging Flow": ("diagram", "food"),
    "Diet Page Screenshot": ("image", "05-diet-plan.png"),
    "Membership Plans Screenshot": ("image", "04-membership-plans.png"),
    "Payment Verification Flow": ("diagram", "payment"),
    "Diet Records Screenshot": ("image", "06-admin-diet-records.png"),
    "Production Request Path": ("diagram", "deployment"),
}

SCREENSHOT_FILES = [
    "01-homepage.png",
    "02-dashboard.png",
    "03-attendance-calendar.png",
    "04-membership-plans.png",
    "05-diet-plan.png",
    "06-admin-diet-records.png",
]


def extract_screenshots():
    deck = Presentation(PPT_SOURCE)
    pictures = [
        shape
        for slide in deck.slides
        for shape in slide.shapes
        if shape.shape_type == 13
    ]
    if len(pictures) < len(SCREENSHOT_FILES):
        raise RuntimeError("The PPT does not contain all six website screenshots.")
    for filename, picture in zip(SCREENSHOT_FILES, pictures):
        (ASSETS / filename).write_bytes(picture.image.blob)

PAGES = [{
    "section": "Cover",
    "title": "FitPluse Website Project Report",
    "body": "A 100-page source-backed report covering project scope, user flows, database records, fitness and nutrition features, membership verification, administration, QA, and deployment. Replace the author/institution line if needed.",
    "takeaway": "English edition · 2026 · FitPluse local website review",
    "source": "Project README, application source, templates, and local browser screenshots.",
    "visual": ("image", "01-homepage.png"),
    "map": "Pages 2-12: project; 13-23: architecture; 24-34: security; 35-45: dashboard; 46-56: fitness; 57-67: nutrition; 68-78: membership; 79-89: administration and QA; 90-100: operations and appendices.",
}]

for chapter, source, context, topics in CHAPTERS:
    assert len(topics) == 11, f"{chapter} should have 11 topic pages"
    for topic in topics:
        title, detail, takeaway = topic[:3]
        PAGES.append({
            "section": chapter,
            "title": title,
            "body": context + " " + detail,
            "takeaway": takeaway,
            "source": source,
            "visual": PAGE_VISUALS.get(title),
        })

assert len(PAGES) == 100, f"Expected 100 pages, got {len(PAGES)}"


def get_font(size, bold=False):
    candidates = [
        Path(r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def draw_flow(name, title, steps):
    width, height = 1500, 500
    image = Image.new("RGB", (width, height), "#" + BG)
    draw = ImageDraw.Draw(image)
    title_font = get_font(32, True)
    body_font = get_font(22, True)
    draw.text((50, 35), title, font=title_font, fill="#" + LIME)
    margin, gap = 38, 22
    node_w = (width - 2 * margin - gap * (len(steps) - 1)) // len(steps)
    top, node_h = 190, 160
    for index, label in enumerate(steps):
        x = margin + index * (node_w + gap)
        draw.rounded_rectangle((x, top, x + node_w, top + node_h), radius=20, fill="#" + PANEL, outline="#" + LIME, width=3)
        words, lines, line = label.split(), [], ""
        for word in words:
            candidate = (line + " " + word).strip()
            if draw.textbbox((0, 0), candidate, font=body_font)[2] > node_w - 28 and line:
                lines.append(line)
                line = word
            else:
                line = candidate
        if line:
            lines.append(line)
        y = top + (node_h - len(lines) * 30) // 2
        for text_line in lines:
            box = draw.textbbox((0, 0), text_line, font=body_font)
            draw.text((x + (node_w - box[2]) // 2, y), text_line, font=body_font, fill="#" + WHITE)
            y += 30
        if index < len(steps) - 1:
            sx, ex, cy = x + node_w + 3, x + node_w + gap - 4, top + node_h // 2
            draw.line((sx, cy, ex, cy), fill="#" + LIME, width=5)
            draw.polygon([(ex, cy), (ex - 12, cy - 9), (ex - 12, cy + 9)], fill="#" + LIME)
    path = ASSETS / f"{name}.png"
    image.save(path)
    return path


FLOWCHARTS = {
    "architecture": draw_flow("architecture", "FitPluse Application Architecture", ["Member browser", "Flask routes", "Auth + validation", "MongoDB records", "Razorpay"]),
    "login": draw_flow("login", "Successful Login and Attendance", ["Submit credentials", "Verify password", "Upsert login day", "Set session", "Render dashboard"]),
    "food": draw_flow("food", "Food Entry and Daily Totals", ["Choose meal", "Enter label values", "Multiply servings", "Save daily entry", "Sum macros"]),
    "payment": draw_flow("payment", "Verified Membership Pass", ["Choose plan", "Create order", "Checkout", "Verify captured payment", "Activate QR"]),
    "deployment": draw_flow("deployment", "Production Request Path", ["Browser", "HTTPS proxy", "Waitress", "Flask", "MongoDB / Razorpay"]),
}


def docx_shading(cell, fill):
    props = cell._tc.get_or_add_tcPr()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:fill"), fill)
    props.append(shade)


def docx_picture(doc, visual):
    kind, name = visual
    path = ASSETS / name if kind == "image" else FLOWCHARTS[name]
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.add_run().add_picture(str(path), width=Inches(5.5 if kind == "image" else 6.4))


def add_page_field(paragraph):
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def make_docx():
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.top_margin, section.bottom_margin = Inches(0.65), Inches(0.62)
    section.left_margin, section.right_margin = Inches(0.72), Inches(0.72)
    styles = doc.styles
    styles["Normal"].font.name = "Aptos"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Aptos")
    styles["Normal"].font.size = Pt(9.5)
    styles["Normal"].font.color.rgb = RGBColor(45, 52, 45)
    styles["Normal"].paragraph_format.space_after = Pt(5)
    styles["Normal"].paragraph_format.line_spacing = 1.05

    header = section.header.paragraphs[0]
    header.text = "FITPLUSE  /  WEBSITE PROJECT REPORT"
    for run in header.runs:
        run.font.size, run.font.bold = Pt(8), True
        run.font.color.rgb = RGBColor(99, 123, 55)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("FitPluse  ·  ").font.size = Pt(8)
    add_page_field(footer)

    for index, page in enumerate(PAGES):
        if index:
            doc.add_page_break()
        if index == 0:
            spacer = doc.add_paragraph()
            spacer.paragraph_format.space_after = Pt(15)
            title = doc.add_paragraph()
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = title.add_run(page["title"])
            run.font.size, run.font.bold = Pt(30), True
            run.font.color.rgb = RGBColor(29, 49, 31)
            subtitle = doc.add_paragraph(page["body"])
            subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p = doc.add_paragraph(page["map"])
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            docx_picture(doc, page["visual"])
            table = doc.add_table(rows=1, cols=1)
            cell = table.cell(0, 0)
            docx_shading(cell, "EEF5DE")
            cell.text = page["takeaway"]
            continue

        label = doc.add_paragraph(page["section"].upper())
        label.paragraph_format.space_after = Pt(3)
        for run in label.runs:
            run.font.size, run.font.bold = Pt(8), True
            run.font.color.rgb = RGBColor(99, 123, 55)
        heading = doc.add_paragraph()
        heading.paragraph_format.space_after = Pt(8)
        run = heading.add_run(page["title"])
        run.font.size, run.font.bold = Pt(21), True
        run.font.color.rgb = RGBColor(29, 49, 31)
        body = doc.add_paragraph(page["body"])
        body.paragraph_format.space_after = Pt(9)
        callout = doc.add_table(rows=1, cols=1)
        cell = callout.cell(0, 0)
        docx_shading(cell, "EEF5DE")
        cell.text = "Implementation note: " + page["takeaway"]
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size, r.font.bold = Pt(9), True
                r.font.color.rgb = RGBColor(51, 72, 36)
        if page.get("visual"):
            docx_picture(doc, page["visual"])
        source = doc.add_paragraph("Evidence: " + page["source"])
        source.paragraph_format.space_before = Pt(4)
        for r in source.runs:
            r.font.size, r.font.italic = Pt(8), True
            r.font.color.rgb = RGBColor(105, 112, 101)

    doc.core_properties.title = "FitPluse Website Project Report"
    doc.core_properties.subject = "100-page functional, technical, and deployment report"
    doc.core_properties.author = "FitPluse"
    doc.save(DOCX_PATH)


def wrap_pdf(c, value, x, y, width, font, size, color, leading):
    lines = simpleSplit(value, font, size, width)
    c.setFont(font, size)
    c.setFillColor(color)
    for line in lines:
        c.drawString(x, y, line)
        y -= leading
    return y


def pdf_picture(c, visual, x, y, max_w, max_h):
    kind, name = visual
    path = ASSETS / name if kind == "image" else FLOWCHARTS[name]
    with Image.open(path) as image:
        iw, ih = image.size
        scale = min(max_w / iw, max_h / ih)
        width, height = iw * scale, ih * scale
        c.drawImage(ImageReader(image), x + (max_w - width) / 2, y - height, width=width, height=height, mask="auto")
    return y - height - 8


def make_pdf():
    width, height = A4
    c = canvas.Canvas(str(PDF_PATH), pagesize=A4)
    c.setTitle("FitPluse Website Project Report")
    c.setAuthor("FitPluse")
    for page_number, page in enumerate(PAGES, start=1):
        c.setFillColor(colors.HexColor("#" + BG))
        c.rect(0, 0, width, height, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#" + LIME))
        c.rect(0, 0, 8, height, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(40, height - 27, "FITPLUSE  /  " + page["section"].upper())
        c.setStrokeColor(colors.HexColor("#344331"))
        c.line(40, height - 38, width - 40, height - 38)

        if page_number == 1:
            c.setFillColor(colors.HexColor("#" + WHITE))
            c.setFont("Helvetica-Bold", 28)
            c.drawString(48, height - 105, "FitPluse Website")
            c.drawString(48, height - 140, "Project Report")
            y = wrap_pdf(c, page["body"], 48, height - 175, width - 96, "Helvetica", 10, colors.HexColor("#" + MUTED), 14)
            y = wrap_pdf(c, page["map"], 48, y - 7, width - 96, "Helvetica", 7.5, colors.HexColor("#" + MUTED), 10)
            pdf_picture(c, page["visual"], 48, y - 8, width - 96, 235)
            c.setFillColor(colors.HexColor("#" + PANEL))
            c.roundRect(45, 60, width - 90, 42, 6, fill=1, stroke=0)
            wrap_pdf(c, page["takeaway"], 57, 84, width - 114, "Helvetica-Bold", 8, colors.HexColor("#" + LIME), 10)
        else:
            c.setFillColor(colors.HexColor("#" + LIME))
            c.setFont("Helvetica-Bold", 8)
            c.drawString(48, height - 65, page["section"].upper())
            title_lines = simpleSplit(page["title"], "Helvetica-Bold", 20, width - 96)
            c.setFillColor(colors.HexColor("#" + WHITE))
            c.setFont("Helvetica-Bold", 20)
            y = height - 94
            for line in title_lines:
                c.drawString(48, y, line)
                y -= 24
            y = wrap_pdf(c, page["body"], 48, y - 6, width - 96, "Helvetica", 9, colors.HexColor("#" + WHITE), 12)
            y -= 7
            c.setFillColor(colors.HexColor("#" + PANEL))
            c.roundRect(44, y - 45, width - 88, 52, 6, fill=1, stroke=0)
            wrap_pdf(c, "IMPLEMENTATION NOTE", 56, y - 12, width - 112, "Helvetica-Bold", 7.5, colors.HexColor("#" + LIME), 9)
            wrap_pdf(c, page["takeaway"], 56, y - 26, width - 112, "Helvetica", 8, colors.HexColor("#" + WHITE), 10)
            y -= 61
            if page.get("visual"):
                pdf_picture(c, page["visual"], 48, y, width - 96, 205)
            source_y = 63
            wrap_pdf(c, "Evidence: " + page["source"], 48, source_y, width - 96, "Helvetica-Oblique", 7, colors.HexColor("#" + MUTED), 8)

        c.setStrokeColor(colors.HexColor("#344331"))
        c.line(40, 42, width - 40, 42)
        c.setFillColor(colors.HexColor("#" + MUTED))
        c.setFont("Helvetica", 7)
        c.drawString(40, 28, "FITPLUSE  |  WEBSITE PROJECT REPORT")
        c.setFillColor(colors.HexColor("#" + LIME))
        c.drawRightString(width - 40, 28, f"{page_number:03d} / 100")
        c.showPage()
    c.save()


if __name__ == "__main__":
    extract_screenshots()
    make_docx()
    make_pdf()
    print(f"DOCX: {DOCX_PATH}")
    print(f"PDF: {PDF_PATH}")
    print(f"Page entries: {len(PAGES)}")
