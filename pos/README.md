# MCTM POS (point of sale + small accounting)

Django 5.2 + PostgreSQL, same look and tools as the spinning mills ERP (`D:\erp`), but its own database:
login page, Users, Roles & Rights, audit columns, the screen engine and the compact layout.

* **One database:** `pos` - users, employees, suppliers, POS and accounts. No link to the ERP database.
* **Folder:** `D:\pos`. It runs on port **8001** (the ERP keeps 8000).

## First install on a PC

### 1. POS database (on the PostgreSQL server, e.g. in pgAdmin › Query Tool as `postgres`)
```sql
CREATE ROLE pos LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE pos OWNER pos;
```

### 2. Code and settings
```
cd /d D:\
git clone https://github.com/<you>/<pos-repo>.git pos      (or unzip the project into D:\pos)
cd D:\pos
setup.bat
```
The first `setup.bat` makes `.env` from `.env.example` and opens it in Notepad: fill in

* `PG_PASSWORD`: the `pos` password from step 1;
* `DJANGO_SECRET_KEY`: any long random text (different from the ERP's).

Run `setup.bat` again: it makes the tables and asks for the first **POS superuser**.

### 3. Start
`run.bat`, then open `http://localhost:8001/` (or `http://<this-pc>:8001/` from other PCs;
add the PC's name or IP to `DJANGO_ALLOWED_HOSTS` in `.env`).

## Users and rights
* **Users:** Administration › Users › **New user**: user name, password, the **employee** the user is
  (Administration › Setup › POS › Employees Entry) and the POS **roles**. Users change their own password
  from the menu at the top right; an administrator can set a new one on the user's page.
* **Roles** are made in **Roles & Rights**: a tick grid of the POS menu (View / Add / Edit / Delete).
* **Superusers** have all rights.
* **Rights checking** starts **OFF**, so everyone sees everything. Switch it ON in Roles & Rights when the
  roles are ready (superuser only).
* **Blocking a user:** untick **May use the POS** on the user's page.
* **Login page:** texts, colours and logo are set in **Administration › Settings › Login Page**.
* **Audit columns:** every POS table has `created_on`, `created_by` (the user's Employee ID) and
  `ip_address`, filled automatically.

## Accounts (taken from simplesales)
The accounts of simplesales (`finance` + `apifinance`, with the parts of `appauth` and `sales` they need)
are in this project, in the POS layout and menu:
* **Accounts** menu: Transactions (Journal Voucher, Ledger / Account transactions, deposits, teller cash),
  Authorize & Query, **Party Accounts**, Reports (Trial Balance, Profit & Loss, Balance Sheet, Receipt & Payment ...).
* **Administration › Setup › Accounts**: Chart of Accounts, Account / Transaction / Client Types, Cash & Bank
  Ledgers, Client Account Mapping, Charges. **Administration › Settings › Accounts Settings**: main ledgers
  and the company lines printed on reports.
* **One branch:** 100 Head Office (made by itself). Every POS user gets its accounts settings on the first
  accounts page (no posting limits; change them in `/admin/` › User settings).
* **Party Accounts:** customers are kept in the POS (`sales_clients`, C000001 ...). Suppliers and employees
  have client id `S<supplier id>` / `E<emp_id>` (button "Open account", or "Open missing supplier accounts").
* Posting, balances and reports are PostgreSQL functions: `finance/sql/finance_functions.sql`, installed by
  `python manage.py install_finance_sql`. `--starter` also loads a starter chart of accounts and types
  (`finance/sql/finance_starter.sql`, setup rows only) when the chart of accounts is empty.
  `setup.bat` / `update.bat` run both.

### First time after this update (in `D:\pos\erp\pos`, venv on)
```
pip install -r requirements.txt
python manage.py makemigrations appauth sales finance apifinance
python manage.py migrate
python manage.py install_finance_sql --starter
```
Then commit the new `appauth/migrations`, `sales/migrations` and `finance/migrations` files to Git
(`push.bat`), so every PC uses the same ones. Open Administration › Settings › Accounts Settings and check the
main ledgers; then Accounts › Party Accounts.

## POS (from the Oracle forms of MENU.mmb)
Every form on the Oracle menu is a screen here (`pos/screen_defs.py`), its tables are `pos/models.py`
(made from the form blocks: there was no dump) and its reports are `pos/reports.py` (from the .rdf queries).

| Oracle menu | Here |
|---|---|
| Entry Forms: Application, EMI Sales, Cash Sales, Sales Return, Customer EMI Setup / Receive, Deposit, Product Purchase / Damage, Book Purchase / Issue / Damage, Transaction Entry | **POS › Entry Forms** |
| Edit Form: Clients Edit Form | POS › Edit Form |
| Report (17 reports) | **POS › Reports** (Show, then Print) |
| Setup Forms: Product, Clients, Center, Book, Transaction Head | **Administration › Setup › POS** (Transaction Head = Chart of Accounts) |
| Setup Forms: Employees, Supplier, Employee Designation | Administration › Setup › POS |
| Setup Forms: User Master | Administration › Users, Roles & Rights |

**Linked with Accounts** (`pos/accounting.py`): purchases, sales, returns, damages, installments, deposits and
transaction entries post an accounts voucher by themselves (cash, stock, sales, cost of goods sold, customer and
supplier accounts, customer deposits). Changing a record cancels its voucher and posts a new one; deleting it
cancels the voucher. The ledgers are in Administration › Settings › Accounts Settings › POS ledgers.

**POS Sale** (POS › POS Sale): scan a barcode (or type a name), take the money, Save & Print a small receipt.
It saves a normal cash sale. Products get their barcode in Product Entry Form.

**Payment types** (Administration › Setup › POS › Payment Types): Cash (default), bKash, Nagad, Card, Bank,
Deposit - on POS Sale, Cash / EMI Sales, Customer EMI Receive and Deposit Entry. Each posts the money to its own
ledger (Cash: the cash ledger; Deposit: Customer Deposits; bKash / Nagad / Card / Bank: their ledger, made by
`setup_pos_accounts` under Bank Accounts). Move a bKash balance to the bank with a Journal Voucher.

**Center and Entered By** come from the logged-in user's employee and are not shown on the entry forms
(Book Issue keeps its Center: where the books go).

**Stock** is worked out from the invoices (purchase + return − sales − damage), as Oracle FUN_PRODUCT_STOCK did.
Memo books issued to a center give the memo numbers of installment receipts.

### First time after this update (in `D:\pos\erp\pos`, venv on)
```
python manage.py makemigrations pos sales
python manage.py migrate
python manage.py install_finance_sql
python manage.py setup_pos_accounts
```
Commit the new `pos/migrations` and `sales/migrations` files. Then: Accounts Settings (check the POS ledgers),
Administration › Setup › POS: centers, product groups and products, memo books, clients; then the entry forms.

## Branches

- Branches are made in **Administration > Setup > POS > Branch Entry**. The branch code is given on save
  (101, 102 ...; 100 = Head Office, made by `setup_pos_accounts`). The same code is the accounts branch, so each
  branch has its own vouchers, cash book, ledgers and Profit & Loss.
- A user's branch is the Branch of their employee (Employees Entry, linked to the user in Users).
- Normal user: new entries go to their branch; lists, look-ups, prints, reports and the accounts pages show only
  their branch. A user without a branch sees no entries and can not save one.
- Administrator (superuser): sees everything. The **Branch** box at the top picks one branch to look at and to
  enter for; "All branches" shows all (new entries then go to the administrator's own employee branch).
- Stock is per branch. **Stock Transfer** sends stock to another branch (Stock Received there); its value goes
  through the Inter Branch ledger of Accounts Settings.
- Old center numbers (1, 2 ...): `use_branch_codes` lists, `use_branch_codes --apply` changes them to their branch
  code (101, 102 ...) in every table. Old vouchers: `move_vouchers_to_branches` (lists) and `--apply` (moves).

## Daily work with Git
* `pull.bat`: get the latest code, back up the `pos` database to `D:\db_backups`, update the tables.
* `push.bat`: save your changes to GitHub. It refuses `.env`, dumps and backups.

## Where things are
| Folder | What |
|---|---|
| `pos_web/` | settings (two databases), menu, login, users, roles & rights pages |
| `hr/` | employees, designations, suppliers (the user - employee link is `Employee.user`) |
| `core/` | roles & rights, settings, audit columns |
| `engine/` | the screen engine (`engine/screens.py`) and its compact templates |
| `pos/` | the POS: tables, screens, reports, prints, accounts posting (`accounting.py`), stock (`stock.py`) |
| `finance/`, `apifinance/` | accounts pages and their lists (simplesales); `finance/sql/` the PostgreSQL functions |
| `appauth/`, `sales/` | what the accounts need: branch, user settings, report tables; customers |
| `pos_web/accounts_views.py` | Accounts Settings and Party Accounts pages |

The Oracle POS forms are converted: `pos/models.py`, `pos/screen_defs.py`, `pos/reports.py`, menu in `pos_web/menu.py`.
