# Frontend Design (version 1, SIMULATED data)

## Stack
React 18 with Vite, Tailwind CSS 3, Recharts, Lucide icons, Axios, React Router. Font: Poppins (installed with npm, no external font server). Tests: Vitest with Testing Library.

## Look and feel
- Reference style: a dark navy sidebar with section headings, a light grey page, white rounded cards, a gradient hero card, ring and donut indicators, bar charts.
- Colors: navy (#10283f family) and medical blue (#1a8fb8 family) for the interface. Green, amber and red are used only for risk levels (Low, Medium, High) and warnings.
- Responsive: on screens below 1024 px the sidebar becomes a slide-in drawer opened from the menu button.

## Structure
src/api/client.js (Axios, token header, error messages) | src/context (AuthContext, DateContext) | src/components (ui, Layout, RequireAuth) | src/pages (Login, Dashboard, placeholders) | src/lib/format.js | src/test.

## Data rules
- Every number on a page comes from the API. Nothing is hardcoded. A test checks this for the dashboard.
- The snapshot date is chosen in the top bar (Latest, Showcase, or any date). Pages reload for that date.
- For dates before 2025-10-01 the dashboard warns that the model was trained on that period (in-sample), so scores are optimistic.
- Asset names, alert sentences and notes are shown as plain text (React escapes them). No page uses dangerouslySetInnerHTML.

## Authentication in the browser
- The login token is kept in sessionStorage and cleared when the tab closes. It expires after 60 minutes. A 401 response signs the user out.
- Menu items and routes for administrators are hidden and blocked for technicians in the UI, and the backend enforces the same rules. Hiding a menu item is a convenience, not security.
- No secrets are stored in the frontend.

## Parts
H1: setup, login, shell, dashboard. H2: priority queue, alerts, equipment, asset detail with trend chart. H3: scheduling, users, audit log, data import.

## Limitations
1. Tokens in browser storage can be stolen by a cross-site scripting bug. Production would use secure cookies and HTTPS.
2. The development proxy is for local use only. Deployment needs a production web server in front of both parts.
3. Visual checks (layout, colors, phone view) are done by a person, not by automated tests.
