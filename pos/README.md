# MCTM POS (point of sale + small accounting)

Django 5.2 + PostgreSQL, same look and tools as the spinning mills ERP (`D:\erp`):
login page, Users, Roles & Rights, audit columns, the screen engine and the compact layout.

* **Own database:** `pos`.
* **From the ERP, live and read only:** login users and passwords, employees (HRM Employee Information) and
  suppliers (Master Data › Supplier). Nothing is ever written to the ERP database.
* **Folder:** `D:\pos`. It runs on port **8001** (the ERP keeps 8000).

## First install on a PC

### 1. POS database (on the PostgreSQL server, e.g. in pgAdmin › Query Tool as `postgres`)
```sql
CREATE ROLE pos LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE pos OWNER pos;
```

### 2. ERP read-only login (connected to the **erp** database as `postgres`)
```sql
CREATE ROLE pos_reader LOGIN PASSWORD 'choose-another-password';
GRANT CONNECT ON DATABASE erp TO pos_reader;
GRANT USAGE ON SCHEMA public TO pos_reader;
GRANT SELECT ON auth_user, hrm_employee, hrm_desig, hrm_user_employee, st_supplier TO pos_reader;
```
This login can only **read** these five tables (users, employees, designations, user ↔ employee link,
suppliers). The POS also opens the ERP connection read-only.

If the POS runs on another PC than the database, the PostgreSQL server must allow that PC
(`pg_hba.conf`), exactly as for the ERP. Keep port 5432 inside the office network.

### 3. Code and settings
```
cd /d D:\
git clone https://github.com/<you>/<pos-repo>.git pos      (or unzip the project into D:\pos)
cd D:\pos
setup.bat
```
The first `setup.bat` makes `.env` from `.env.example` and opens it in Notepad: fill in

* `PG_PASSWORD`: the `pos` password from step 1;
* `ERP_HOST`, `ERP_DB`, `ERP_USER=pos_reader`, `ERP_PASSWORD`: the ERP database and the login from step 2;
* `DJANGO_SECRET_KEY`: any long random text (different from the ERP's).

Run `setup.bat` again: it makes the tables and asks for a **POS superuser**. That user has its own
password and can log in even when the ERP database cannot be reached. Use it for emergencies.

### 4. Start
`run.bat`, then open `http://localhost:8001/` (or `http://<this-pc>:8001/` from other PCs;
add the PC's name or IP to `DJANGO_ALLOWED_HOSTS` in `.env`).

## Users and rights
* **Login:** with the **ERP user name and password** (e.g. the Employee ID). The POS has no passwords of its
  own for these users, so change passwords in the ERP.
* **First login:** the user appears in **Administration › Users** of the POS. There you give POS **roles**.
  Make the roles in **Roles & Rights**: a tick grid of the POS menu (View / Add / Edit / Delete). It works as
  in the ERP.
* **Superusers:** ERP superusers are POS superusers and have all rights.
* **Rights checking** starts **OFF**, so everyone sees everything. Switch it ON in Roles & Rights when the
  roles are ready (superuser only).
* **Blocking a user:** a user blocked in the ERP is signed out of the POS within 10 minutes and blocked here
  too. When the ERP allows them again, tick **May use the POS** on their POS user page. You can also block a
  user in the POS only.
* **Login page:** texts, colours and logo are set in **Administration › Settings › Login Page**.
* **Audit columns:** every POS table has `created_on`, `created_by` (the user's Employee ID) and
  `ip_address`, filled automatically.

## Daily work with Git
* `pull.bat`: get the latest code, back up the `pos` database to `D:\db_backups`, update the tables.
* `push.bat`: save your changes to GitHub. It refuses `.env`, dumps and backups.

## Where things are
| Folder | What |
|---|---|
| `pos_web/` | settings (two databases), menu, login, users, roles & rights pages |
| `erp/` | read-only models on the ERP tables + ERP login (`erp/auth.py`) |
| `core/` | roles & rights, settings, audit columns |
| `engine/` | the screen engine (`engine/screens.py`) and its compact templates |
| `pos/` | the POS itself: models, `screen_defs.py`, pages, made from the Oracle POS forms |

**Next step:** send the Oracle POS forms (`.fmb`, `.mmb`, `.rdf`, table/function export). They become
`pos/models.py`, `pos/screen_defs.py` and the menu in `pos_web/menu.py`.
