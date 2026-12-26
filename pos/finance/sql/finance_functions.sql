-- Accounts (finance) PostgreSQL functions, taken from simplesales (structure only, no data).
-- Installed by: python manage.py install_finance_sql   (safe to run again: CREATE OR REPLACE)

DO $do$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'charge_type') THEN
    CREATE TYPE charge_type AS (
	charges_id character varying(20),
	charges_code character varying(20),
	charges_name character varying(200),
	charge_amount numeric(22,2)
);
  END IF;
END $do$;

DO $do$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'type_emi_repayment_details') THEN
    CREATE TYPE type_emi_repayment_details AS (
	serial_no integer,
	transaction_date date,
	last_transaction_date date,
	total_due_day integer,
	todays_total_receive numeric(22,2),
	receive_amount numeric(22,2),
	principal_receive numeric(22,2),
	profit_receive numeric(22,2),
	charge_receive numeric(22,2),
	todays_inst_recover numeric(22,2),
	todays_principal_recover numeric(22,2),
	todays_profit_recover numeric(22,2),
	total_receive_amount numeric(22,2),
	total_principal_receive numeric(22,2),
	total_profit_receive numeric(22,2),
	total_penalty_receive numeric(22,2),
	ason_due_recover numeric(22,2),
	ason_principal_due_recover numeric(22,2),
	ason_profit_due_recover numeric(22,2),
	ason_advance_recover numeric(22,2),
	ason_principal_advance_recover numeric(22,2),
	ason_profit_advance_recover numeric(22,2),
	ason_repayment_due numeric(22,2),
	ason_principal_due numeric(22,2),
	ason_profit_due numeric(22,2),
	asof_repayment_due numeric(22,2),
	asof_principal_due numeric(22,2),
	asof_profit_due numeric(22,2),
	ason_repayment_overdue numeric(22,2),
	ason_principal_overdue numeric(22,2),
	ason_profit_overdue numeric(22,2),
	ason_penalty_charge numeric(22,2),
	asof_repayment_overdue numeric(22,2),
	asof_principal_overdue numeric(22,2),
	asof_profit_overdue numeric(22,2),
	asof_penalty_charge numeric(22,2),
	ason_emi_outstanding numeric(22,2)
);
  END IF;
END $do$;

-- fn_finance_acbal_hist
CREATE OR REPLACE FUNCTION fn_finance_acbal_hist(p_account_number character, p_ason_date date, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_account_list             RECORD;
   rec_date_list                RECORD;
   w_calculate_date             DATE;
   w_current_business_day       DATE;
   w_total_debit_sum            NUMERIC (22, 2) := 0;
   w_total_credit_sum           NUMERIC (22, 2) := 0;
   w_account_balance            NUMERIC (22, 2) := 0;
   w_account_balance_prev       NUMERIC (22, 2) := 0;
   w_cum_debit_sum              NUMERIC (22, 2) := 0;
   w_cum_credit_sum             NUMERIC (22, 2) := 0;
   w_principal_credit_sum       NUMERIC (22, 2);
   w_principal_debit_sum        NUMERIC (22, 2);
   w_principal_balance          NUMERIC (22, 2);
   w_profit_credit_sum          NUMERIC (22, 2);
   w_profit_debit_sum           NUMERIC (22, 2);
   w_profit_balance             NUMERIC (22, 2);
   w_charge_credit_sum          NUMERIC (22, 2);
   w_charge_debit_sum           NUMERIC (22, 2);
   w_charge_balance             NUMERIC (22, 2);
   w_cum_charge_credit_sum      NUMERIC (22, 2);
   w_cum_charge_debit_sum       NUMERIC (22, 2);
   w_cum_principal_credit_sum   NUMERIC (22, 2);
   w_cum_principal_debit_sum    NUMERIC (22, 2);
   w_cum_profit_credit_sum      NUMERIC (22, 2);
   w_cum_profit_debit_sum       NUMERIC (22, 2);
   w_status                     VARCHAR;
   w_errm                       VARCHAR;
BEGIN
   FOR rec_account_list
      IN (SELECT branch_code,
                 account_number,
                 account_balance,
                 last_transaction_date,
                 last_balance_update
            FROM finance_accounts_balance
           WHERE account_number = p_account_number AND NOT is_balance_updated)
   LOOP
      w_calculate_date := rec_account_list.last_balance_update;

      BEGIN
         SELECT COALESCE (account_balance, 0.00),
                COALESCE (cum_credit_sum, 0.00),
                COALESCE (cum_debit_sum, 0.00),
                COALESCE (principal_credit_sum, 0.00),
                COALESCE (principal_debit_sum, 0.00),
                COALESCE (principal_balance, 0.00),
                COALESCE (profit_credit_sum, 0.00),
                COALESCE (profit_debit_sum, 0.00),
                COALESCE (profit_balance, 0.00),
                COALESCE (charge_credit_sum, 0.00),
                COALESCE (charge_debit_sum, 0.00),
                COALESCE (charge_balance, 0.00),
                COALESCE (cum_charge_credit_sum, 0.00),
                COALESCE (cum_charge_debit_sum, 0.00),
                COALESCE (cum_principal_credit_sum, 0.00),
                COALESCE (cum_principal_debit_sum, 0.00),
                COALESCE (cum_profit_credit_sum, 0.00),
                COALESCE (cum_profit_debit_sum, 0.00)
           INTO w_account_balance,
                w_cum_credit_sum,
                w_cum_debit_sum,
                w_principal_credit_sum,
                w_principal_debit_sum,
                w_principal_balance,
                w_profit_credit_sum,
                w_profit_debit_sum,
                w_profit_balance,
                w_charge_credit_sum,
                w_charge_debit_sum,
                w_charge_balance,
                w_cum_charge_credit_sum,
                w_cum_charge_debit_sum,
                w_cum_principal_credit_sum,
                w_cum_principal_debit_sum,
                w_cum_profit_credit_sum,
                w_cum_profit_debit_sum
           FROM finance_accounts_balance_hist h
          WHERE     h.account_number = rec_account_list.account_number
                AND h.transaction_date =
                    (SELECT max (transaction_date)
                      FROM finance_accounts_balance_hist
                     WHERE     account_number =
                               rec_account_list.account_number
                           AND transaction_date <= w_calculate_date - 1);
      END;

      w_account_balance := COALESCE (w_account_balance, 0.00);
      w_cum_credit_sum := COALESCE (w_cum_credit_sum, 0.00);
      w_cum_debit_sum := COALESCE (w_cum_debit_sum, 0.00);
      w_principal_credit_sum := COALESCE (w_principal_credit_sum, 0.00);
      w_principal_debit_sum := COALESCE (w_principal_debit_sum, 0.00);
      w_principal_balance := COALESCE (w_principal_balance, 0.00);
      w_profit_credit_sum := COALESCE (w_profit_credit_sum, 0.00);
      w_profit_debit_sum := COALESCE (w_profit_debit_sum, 0.00);
      w_profit_balance := COALESCE (w_profit_balance, 0.00);
      w_charge_credit_sum := COALESCE (w_charge_credit_sum, 0.00);
      w_charge_debit_sum := COALESCE (w_charge_debit_sum, 0.00);
      w_charge_balance := COALESCE (w_charge_balance, 0.00);
      w_cum_charge_credit_sum := COALESCE (w_cum_charge_credit_sum, 0.00);
      w_cum_charge_debit_sum := COALESCE (w_cum_charge_debit_sum, 0.00);
      w_cum_principal_credit_sum :=
         COALESCE (w_cum_principal_credit_sum, 0.00);
      w_cum_principal_debit_sum := COALESCE (w_cum_principal_debit_sum, 0.00);
      w_cum_profit_credit_sum := COALESCE (w_cum_profit_credit_sum, 0.00);
      w_cum_profit_debit_sum := COALESCE (w_cum_profit_debit_sum, 0.00);

      FOR rec_date_list
         IN (  SELECT transaction_date,
                      COALESCE (SUM (debit_amount), 0.00)
                         total_debit_amount,
                      COALESCE (sum (credit_amount), 0.00)
                         total_credit_amount,
                      COALESCE (sum (principal_debit_amount), 0.00)
                         principal_debit_amount,
                      COALESCE (sum (principal_credit_amount), 0.00)
                         principal_credit_amount,
                      COALESCE (sum (profit_debit_amount), 0.00)
                         profit_debit_amount,
                      COALESCE (sum (profit_credit_amount), 0.00)
                         profit_credit_amount,
                      COALESCE (sum (charge_debit_amount), 0.00)
                         charge_debit_amount,
                      COALESCE (sum (charge_credit_amount), 0.00)
                         charge_credit_amount
                 FROM (SELECT transaction_date,
                              (CASE
                                  WHEN tran_debit_credit = 'D' THEN tran_amount
                                  ELSE 0
                               END) debit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'C' THEN tran_amount
                                  ELSE 0
                               END) credit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'D'
                                  THEN
                                     COALESCE (principal_amount, 0.00)
                                  ELSE
                                     0
                               END) principal_debit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'C'
                                  THEN
                                     COALESCE (principal_amount, 0.00)
                                  ELSE
                                     0
                               END) principal_credit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'D'
                                  THEN
                                     COALESCE (profit_amount, 0.00)
                                  ELSE
                                     0
                               END) profit_debit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'C'
                                  THEN
                                     COALESCE (profit_amount, 0.00)
                                  ELSE
                                     0
                               END) profit_credit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'D'
                                  THEN
                                     COALESCE (charge_amount, 0.00)
                                  ELSE
                                     0
                               END) charge_debit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'C'
                                  THEN
                                     COALESCE (charge_amount, 0.00)
                                  ELSE
                                     0
                               END) charge_credit_amount
                         FROM finance_transaction_details S
                        WHERE     account_number = p_account_number
                              AND s.cancel_by IS NULL
                              AND transaction_date >
                                  rec_account_list.last_balance_update - 1) T
             GROUP BY transaction_date
             ORDER BY transaction_date)
      LOOP
         w_calculate_date := rec_date_list.transaction_date;
         w_total_credit_sum := rec_date_list.total_credit_amount;
         w_total_debit_sum := rec_date_list.total_debit_amount;
         w_cum_credit_sum :=
            w_cum_credit_sum + rec_date_list.total_credit_amount;
         w_cum_debit_sum :=
            w_cum_debit_sum + rec_date_list.total_debit_amount;
         w_account_balance :=
            w_account_balance + (w_total_credit_sum - w_total_debit_sum);

         w_principal_credit_sum := rec_date_list.principal_credit_amount;
         w_principal_debit_sum := rec_date_list.principal_debit_amount;
         w_principal_balance :=
              w_principal_balance
            + (w_principal_credit_sum - w_principal_debit_sum);
         w_cum_principal_credit_sum :=
              w_cum_principal_credit_sum
            + rec_date_list.principal_credit_amount;
         w_cum_principal_debit_sum :=
            w_cum_principal_debit_sum + rec_date_list.principal_debit_amount;

         w_profit_credit_sum := rec_date_list.profit_credit_amount;
         w_profit_debit_sum := rec_date_list.profit_debit_amount;
         w_profit_balance :=
            w_profit_balance + (w_profit_credit_sum - w_profit_debit_sum);
         w_cum_profit_credit_sum :=
            w_cum_profit_credit_sum + rec_date_list.profit_credit_amount;
         w_cum_profit_debit_sum :=
            w_cum_profit_debit_sum + rec_date_list.profit_debit_amount;

         w_charge_credit_sum := rec_date_list.charge_credit_amount;
         w_charge_debit_sum := rec_date_list.charge_debit_amount;
         w_charge_balance :=
            w_charge_balance + (w_charge_credit_sum - w_charge_debit_sum);
         w_cum_charge_credit_sum :=
            w_cum_charge_credit_sum + rec_date_list.charge_credit_amount;
         w_cum_charge_debit_sum :=
            w_cum_charge_debit_sum + rec_date_list.charge_debit_amount;

         DELETE FROM
            finance_accounts_balance_hist
               WHERE     account_number = rec_account_list.account_number
                     AND transaction_date = w_calculate_date;

         INSERT INTO finance_accounts_balance_hist (branch_code,
                                                    account_number,
                                                    transaction_date,
                                                    total_debit_sum,
                                                    total_credit_sum,
                                                    account_balance,
                                                    cum_debit_sum,
                                                    cum_credit_sum,
                                                    principal_credit_sum,
                                                    principal_debit_sum,
                                                    principal_balance,
                                                    profit_credit_sum,
                                                    profit_debit_sum,
                                                    profit_balance,
                                                    charge_credit_sum,
                                                    charge_debit_sum,
                                                    charge_balance,
                                                    cum_charge_credit_sum,
                                                    cum_charge_debit_sum,
                                                    cum_principal_credit_sum,
                                                    cum_principal_debit_sum,
                                                    cum_profit_credit_sum,
                                                    cum_profit_debit_sum,
                                                    app_user_id,
                                                    app_data_time)
              VALUES (rec_account_list.branch_code,
                      rec_account_list.account_number,
                      w_calculate_date,
                      w_total_debit_sum,
                      w_total_credit_sum,
                      w_account_balance,
                      w_cum_debit_sum,
                      w_cum_credit_sum,
                      w_principal_credit_sum,
                      w_principal_debit_sum,
                      w_principal_balance,
                      w_profit_credit_sum,
                      w_profit_debit_sum,
                      w_profit_balance,
                      w_charge_credit_sum,
                      w_charge_debit_sum,
                      w_charge_balance,
                      w_cum_charge_credit_sum,
                      w_cum_charge_debit_sum,
                      w_cum_principal_credit_sum,
                      w_cum_principal_debit_sum,
                      w_cum_profit_credit_sum,
                      w_cum_profit_debit_sum,
                      'SYSTEM',
                      current_timestamp);
      END LOOP;

      UPDATE finance_accounts_balance
         SET last_balance_update = w_calculate_date,
             is_balance_updated = TRUE
       WHERE account_number = p_account_number;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_finance_balance_histac
CREATE OR REPLACE FUNCTION fn_finance_balance_histac(p_branch_code integer, p_account_number character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_current_business_day   DATE;
   rec_gl_list              RECORD;
   rec_account_list         RECORD;
   w_account_number         VARCHAR;
BEGIN
   FOR rec_account_list
      IN (SELECT branch_code,
                 account_number,
                 account_balance,
                 last_transaction_date,
                 last_balance_update
            FROM finance_accounts_balance
           WHERE branch_code = p_branch_code AND NOT is_balance_updated)
   LOOP
      w_account_number := rec_account_list.account_number;

      BEGIN
         SELECT *
         INTO w_status, w_errm
         FROM fn_finance_acbal_hist (rec_account_list.account_number,
                                     rec_account_list.last_transaction_date);

         IF w_status = 'E'
         THEN
            RAISE EXCEPTION
            USING MESSAGE =
                        'Error From Account Balance History for Account'
                     || rec_account_list.account_number
                     || ' '
                     || w_errm;
         END IF;
      END;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_balance_history
CREATE OR REPLACE FUNCTION fn_finance_balance_history(p_branch_code integer, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_current_business_day   DATE;
   rec_gl_list              RECORD;
   rec_account_list         RECORD;
   w_account_number         VARCHAR;
BEGIN
   FOR rec_gl_list
      IN (SELECT branch_code,
                 gl_code,
                 total_debit_sum,
                 total_credit_sum,
                 gl_balance,
                 last_transaction_date,
                 last_balance_update
            FROM finance_ledger_balance
           WHERE branch_code = p_branch_code AND NOT is_balance_updated)
   LOOP
      BEGIN
         SELECT *
         INTO w_status, w_errm
         FROM fn_finance_glbal_hist (rec_gl_list.gl_code,
                                     rec_gl_list.branch_code,
                                     rec_gl_list.last_transaction_date);

         IF w_status = 'E'
         THEN
            w_errm :=
                  'Error From Ledger Balance History for Ledger'
               || rec_gl_list.gl_code
               || ' '
               || w_errm;
            RAISE EXCEPTION USING MESSAGE = w_errm;
         END IF;

         SELECT w_status, w_errm
           INTO w_status, w_errm
           FROM fn_finance_glmonbal_hist (rec_gl_list.gl_code,
                                          rec_gl_list.branch_code,
                                          rec_gl_list.last_transaction_date);

         IF w_status = 'E'
         THEN
            RAISE EXCEPTION USING MESSAGE = w_errm;
         END IF;

         SELECT w_status, w_errm
           INTO w_status, w_errm
           FROM fn_finance_glmonbal_recpay_hist (
                   rec_gl_list.gl_code,
                   rec_gl_list.branch_code,
                   rec_gl_list.last_transaction_date);

         IF w_status = 'E'
         THEN
            RAISE EXCEPTION USING MESSAGE = w_errm;
         END IF;
      END;
   END LOOP;

   FOR rec_gl_list
      IN (SELECT branch_code, gl_code, last_transaction_date
            FROM finance_cash_and_bank_ledger
           WHERE branch_code = p_branch_code AND NOT is_balance_updated)
   LOOP
      SELECT *
      INTO w_status, w_errm
      FROM fn_finance_glbal_recpay_hist (rec_gl_list.gl_code,
                                         rec_gl_list.branch_code,
                                         rec_gl_list.last_transaction_date);

      IF w_status = 'E'
      THEN
         w_errm :=
               'Error From Receipt Payment History for Ledger'
            || rec_gl_list.gl_code
            || ' '
            || w_errm;
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   END LOOP;

   FOR rec_account_list
      IN (SELECT branch_code,
                 account_number,
                 account_balance,
                 last_transaction_date,
                 last_balance_update
            FROM finance_accounts_balance
           WHERE branch_code = p_branch_code AND NOT is_balance_updated)
   LOOP
      w_account_number := rec_account_list.account_number;

      BEGIN
         SELECT *
         INTO w_status, w_errm
         FROM fn_finance_acbal_hist (rec_account_list.account_number,
                                     rec_account_list.last_transaction_date);

         IF w_status = 'E'
         THEN
            RAISE EXCEPTION
            USING MESSAGE =
                        'Error From Account Balance History for Account'
                     || rec_account_list.account_number
                     || ' '
                     || w_errm;
         END IF;
      END;
   END LOOP;



   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_get_ason_acbal
CREATE OR REPLACE FUNCTION fn_finance_get_ason_acbal(p_account_number character, p_ason_date date, OUT o_account_balance numeric, OUT o_block_amount numeric, OUT o_total_credit numeric, OUT o_total_debit numeric) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_current_business_day       DATE;
   w_account_balance            NUMERIC (22, 2) := 0;
   W_minimum_balance_required   NUMERIC (22, 2) := 0;
   w_total_credit               NUMERIC (22, 2) := 0;
   w_total_debit                NUMERIC (22, 2) := 0;
   w_products_type              CHARACTER (10);
   w_phone_number               CHARACTER (20);
   w_total_block_amount         NUMERIC (22, 2) := 0;
   w_status                     VARCHAR;
   w_errm                       VARCHAR;
   w_last_balance_update        DATE;
   w_last_transaction_date      DATE;
BEGIN
   SELECT account_balance,
          total_debit_amount,
          total_credit_amount,
          account_type,
          phone_number,
          last_balance_update,
          last_transaction_date
     INTO w_account_balance,
          w_total_debit,
          w_total_credit,
          w_products_type,
          w_phone_number,
          w_last_balance_update,
          w_last_transaction_date
     FROM finance_accounts_balance
    WHERE account_number = p_account_number;

   IF     w_last_balance_update = w_last_transaction_date
      AND p_ason_date = w_last_transaction_date
   THEN
      w_account_balance := w_account_balance;
   ELSE
      SELECT account_balance, cum_debit_sum, cum_credit_sum
        INTO w_account_balance, w_total_debit, w_total_credit
        FROM finance_accounts_balance_hist h
       WHERE     h.account_number = p_account_number
             AND h.transaction_date =
                 (SELECT max (transaction_date)
                   FROM finance_accounts_balance_hist
                  WHERE     account_number = p_account_number
                        AND transaction_date <= p_ason_date);
   END IF;

   o_account_balance := COALESCE (w_account_balance, 0.00);
   o_block_amount := COALESCE (w_total_block_amount, 0.00);
   o_total_credit := COALESCE (w_total_credit, 0.00);
   o_total_debit := COALESCE (w_total_debit, 0.00);
END;
$$;

-- fn_finance_get_ason_glbal
CREATE OR REPLACE FUNCTION fn_finance_get_ason_glbal(p_branch_code integer, p_gl_code character, p_ason_date date, OUT o_gl_balance numeric, OUT o_gl_credit numeric, OUT o_gl_debit numeric, OUT o_block_amount numeric, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_ledger_banalce          NUMERIC (22, 2) := 0;
   w_credit_banalce          NUMERIC (22, 2) := 0;
   w_debit_banalce           NUMERIC (22, 2) := 0;
   w_last_balance_update     DATE;
   w_last_transaction_date   DATE;
   w_status                  VARCHAR;
   w_errm                    VARCHAR;
BEGIN
   o_gl_balance := w_ledger_banalce;
   o_gl_credit := COALESCE (w_credit_banalce, 0.00);
   o_gl_debit := COALESCE (w_debit_banalce, 0.00);
   o_block_amount := 0.00;

   IF p_branch_code = 0
   THEN
      SELECT sum (gl_balance),
             sum (total_credit_sum),
             sum (total_debit_sum),
             min (last_balance_update),
             max (last_transaction_date)
        INTO w_ledger_banalce,
             w_credit_banalce,
             w_debit_banalce,
             w_last_balance_update,
             w_last_transaction_date
        FROM finance_ledger_balance
       WHERE gl_code = p_gl_code;

      IF     w_last_balance_update = w_last_transaction_date
         AND p_ason_date = w_last_transaction_date
      THEN
         w_ledger_banalce := w_ledger_banalce;
      ELSE
         SELECT sum (gl_balance) gl_balance,
                sum (cum_credit_sum),
                sum (cum_debit_sum)
           INTO w_ledger_banalce, w_credit_banalce, w_debit_banalce
           FROM finance_ledger_balance_hist h,
                (  SELECT branch_code,
                          max (transaction_date) last_transaction_date
                     FROM finance_ledger_balance_hist g
                    WHERE     g.gl_code = p_gl_code
                          AND transaction_date <= p_ason_date
                 GROUP BY branch_code) b
          WHERE     h.gl_code = p_gl_code
                AND h.transaction_date = b.last_transaction_date
                AND h.branch_code = b.branch_code;
      END IF;
   ELSIF p_branch_code > 0
   THEN
      SELECT sum (gl_balance),
             sum (total_credit_sum),
             sum (total_debit_sum),
             min (last_balance_update),
             max (last_transaction_date)
        INTO w_ledger_banalce,
             w_credit_banalce,
             w_debit_banalce,
             w_last_balance_update,
             w_last_transaction_date
        FROM finance_ledger_balance
       WHERE gl_code = p_gl_code AND branch_code = p_branch_code;


      IF     w_last_balance_update = w_last_transaction_date
         AND p_ason_date = w_last_transaction_date
      THEN
         w_ledger_banalce := w_ledger_banalce;
      ELSE
         SELECT sum (gl_balance) gl_balance,
                sum (cum_credit_sum),
                sum (cum_debit_sum)
           INTO w_ledger_banalce, w_credit_banalce, w_debit_banalce
           FROM finance_ledger_balance_hist h,
                (  SELECT branch_code,
                          max (transaction_date) last_transaction_date
                     FROM finance_ledger_balance_hist g
                    WHERE     g.gl_code = p_gl_code
                          AND g.branch_code = p_branch_code
                          AND g.transaction_date <= p_ason_date
                 GROUP BY branch_code) b
          WHERE     h.gl_code = p_gl_code
                AND h.branch_code = p_branch_code
                AND h.transaction_date = b.last_transaction_date
                AND h.branch_code = b.branch_code;
      END IF;
   END IF;

   w_ledger_banalce := COALESCE (w_ledger_banalce, 0.00);

   o_gl_balance := w_ledger_banalce;
   o_gl_credit := COALESCE (w_credit_banalce, 0.00);
   o_gl_debit := COALESCE (w_debit_banalce, 0.00);
   o_block_amount := 0.00;
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_get_charges
CREATE OR REPLACE FUNCTION fn_finance_get_charges(p_amount numeric DEFAULT 0, p_actype_code character DEFAULT ''::bpchar, p_charge_code character DEFAULT ''::bpchar, p_account_opening boolean DEFAULT false, p_account_closing boolean DEFAULT false) RETURNS SETOF public.charge_type
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_current_business_day   DATE;
   result_record            charge_type;
   rec_open_list            RECORD;
BEGIN
   /*
   CREATE TYPE charge_type AS (charges_code varchar(20), charge_amount NUMERIC (22, 2));

   result_record.charges_code := '1';
   result_record.charge_amount := '1';
   RETURN NEXT
      result_record;

   result_record.charges_code := '2';
   result_record.charge_amount := '2';
   RETURN NEXT
      result_record;
   */

   IF CHAR_LENGTH (p_charge_code) > 1
   THEN
      FOR rec_open_list
         IN (SELECT charges_id,
                    charges_code,
                    charges_name,
                    charge_amount,
                    charge_type,
                    charge_percentage
               FROM finance_charges
              WHERE     charges_code = p_charge_code
                    AND p_amount BETWEEN charge_from_amount
                                     AND charge_upto_amount)
      LOOP
         IF rec_open_list.charge_type = 'F'
         THEN
            result_record.charges_id := rec_open_list.charges_id;
            result_record.charges_code := rec_open_list.charges_code;
            result_record.charges_name := rec_open_list.charges_name;
            result_record.charge_amount := rec_open_list.charge_amount;
            RETURN NEXT
               result_record;
         ELSE
            result_record.charges_id := rec_open_list.charges_id;
            result_record.charges_code := rec_open_list.charges_code;
            result_record.charges_name := rec_open_list.charges_name;
            result_record.charge_amount :=
               (p_amount * (rec_open_list.charge_percentage / 100));
            RETURN NEXT
               result_record;
         END IF;
      END LOOP;
   ELSE
      IF p_account_opening
      THEN
         FOR rec_open_list
            IN (SELECT charges_id,
                       charges_code,
                       charges_name,
                       charge_amount,
                       charge_type,
                       charge_percentage
                  FROM finance_charges
                 WHERE     actype_code = p_actype_code
                       AND account_opening_charge = p_account_opening
                       AND p_amount BETWEEN charge_from_amount
                                        AND charge_upto_amount)
         LOOP
            IF rec_open_list.charge_type = 'F'
            THEN
               result_record.charges_id := rec_open_list.charges_id;
               result_record.charges_code := rec_open_list.charges_code;
               result_record.charges_name := rec_open_list.charges_name;
               result_record.charge_amount := rec_open_list.charge_amount;
               RETURN NEXT
                  result_record;
            ELSE
               result_record.charges_id := rec_open_list.charges_id;
               result_record.charges_code := rec_open_list.charges_code;
               result_record.charges_name := rec_open_list.charges_name;
               result_record.charge_amount :=
                  (p_amount * (rec_open_list.charge_percentage / 100));
               RETURN NEXT
                  result_record;
            END IF;
         END LOOP;
      END IF;

      IF p_account_closing
      THEN
         FOR rec_open_list
            IN (SELECT charges_id,
                       charges_code,
                       charges_name,
                       charge_amount,
                       charge_type,
                       charge_percentage
                  FROM finance_charges
                 WHERE     actype_code = p_actype_code
                       AND account_closing_charge = p_account_closing
                       AND p_amount BETWEEN charge_from_amount
                                        AND charge_upto_amount)
         LOOP
            IF rec_open_list.charge_type = 'F'
            THEN
               result_record.charges_id := rec_open_list.charges_id;
               result_record.charges_code := rec_open_list.charges_code;
               result_record.charges_name := rec_open_list.charges_name;
               result_record.charge_amount := rec_open_list.charge_amount;
               RETURN NEXT
                  result_record;
            ELSE
               result_record.charges_id := rec_open_list.charges_id;
               result_record.charges_code := rec_open_list.charges_code;
               result_record.charges_name := rec_open_list.charges_name;
               result_record.charge_amount :=
                  (p_amount * (rec_open_list.charge_percentage / 100));
               RETURN NEXT
                  result_record;
            END IF;
         END LOOP;
      END IF;
   END IF;

   RETURN;
EXCEPTION
   WHEN OTHERS
   THEN
      NULL;
END;
$$;

-- fn_finance_glbal_hist
CREATE OR REPLACE FUNCTION fn_finance_glbal_hist(p_gl_code character, p_branch_code integer, p_ason_date date, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_gl_list              RECORD;
   rec_date_list            RECORD;
   w_current_business_day   DATE;
   w_calculate_date         DATE;
   w_total_debit_sum        NUMERIC (22, 2) := 0;
   w_total_credit_sum       NUMERIC (22, 2) := 0;
   w_ledger_banalce         NUMERIC (22, 2) := 0;
   w_ledger_banalce_prev    NUMERIC (22, 2) := 0;
   w_principal_banalce      NUMERIC (22, 2) := 0;
   w_interest_banalce       NUMERIC (22, 2) := 0;
   w_charge_banalce         NUMERIC (22, 2) := 0;
   w_cum_credit_sum         NUMERIC (22, 2) := 0;
   w_cum_debit_sum          NUMERIC (22, 2) := 0;
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
BEGIN
   FOR rec_gl_list
      IN (SELECT branch_code,
                 gl_code,
                 total_debit_sum,
                 total_credit_sum,
                 gl_balance,
                 last_transaction_date,
                 last_balance_update
            FROM finance_ledger_balance
           WHERE     branch_code = p_branch_code
                 AND gl_code = p_gl_code
                 AND NOT is_balance_updated)
   LOOP
      w_calculate_date := rec_gl_list.last_balance_update;

      BEGIN
         SELECT o_gl_balance, o_gl_credit, o_gl_debit
           INTO w_ledger_banalce, w_cum_credit_sum, w_cum_debit_sum
           FROM fn_finance_get_ason_glbal (rec_gl_list.branch_code,
                                           p_gl_code,
                                           w_calculate_date - 1);
      END;

      FOR rec_date_list
         IN (  SELECT transaction_date,
                      COALESCE (SUM (debit_amount), 0.00) total_debit_amount,
                      COALESCE (sum (credit_amount), 0.00) total_credit_amount
                 FROM (SELECT transaction_date,
                              (CASE
                                  WHEN tran_debit_credit = 'D' THEN tran_amount
                                  ELSE 0
                               END) debit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'C' THEN tran_amount
                                  ELSE 0
                               END) credit_amount
                         FROM finance_transaction_details S
                        WHERE     tran_gl_code = p_gl_code
                              AND s.cancel_by IS NULL
                              AND s.auth_by IS NOT NULL
                              AND acbrn_code = p_branch_code
                              AND transaction_date >
                                  rec_gl_list.last_balance_update - 1) T
             GROUP BY transaction_date
             ORDER BY transaction_date)
      LOOP
         w_calculate_date := rec_date_list.transaction_date;
         w_total_credit_sum := rec_date_list.total_credit_amount;
         w_total_debit_sum := rec_date_list.total_debit_amount;
         w_cum_credit_sum :=
            w_cum_credit_sum + rec_date_list.total_credit_amount;
         w_cum_debit_sum :=
            w_cum_debit_sum + rec_date_list.total_debit_amount;
         w_ledger_banalce :=
            w_ledger_banalce + (w_total_credit_sum - w_total_debit_sum);

         DELETE FROM
            finance_ledger_balance_hist
               WHERE     branch_code = rec_gl_list.branch_code
                     AND gl_code = p_gl_code
                     AND transaction_date = w_calculate_date;

         INSERT INTO finance_ledger_balance_hist (branch_code,
                                                  transaction_date,
                                                  gl_code,
                                                  total_debit_sum,
                                                  total_credit_sum,
                                                  cum_credit_sum,
                                                  cum_debit_sum,
                                                  gl_balance,
                                                  app_user_id,
                                                  app_data_time)
              VALUES (rec_gl_list.branch_code,
                      w_calculate_date,
                      p_gl_code,
                      COALESCE (w_total_debit_sum, 0.00),
                      COALESCE (w_total_credit_sum, 0.00),
                      COALESCE (w_cum_credit_sum, 0.00),
                      COALESCE (w_cum_debit_sum, 0.00),
                      COALESCE (w_ledger_banalce, 0.00),
                      'SYSTEM',
                      current_timestamp);
      END LOOP;

      UPDATE finance_ledger_balance
         SET last_balance_update = w_calculate_date,
             is_balance_updated = TRUE
       WHERE branch_code = rec_gl_list.branch_code AND gl_code = p_gl_code;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_finance_glbal_recpay_hist
CREATE OR REPLACE FUNCTION fn_finance_glbal_recpay_hist(p_gl_code character, p_branch_code integer, p_ason_date date, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_gl_list              RECORD;
   rec_date_list            RECORD;
   w_current_business_day   DATE;
   w_calculate_date         DATE;
   w_total_debit_sum        NUMERIC (22, 2) := 0;
   w_total_credit_sum       NUMERIC (22, 2) := 0;
   w_ledger_banalce         NUMERIC (22, 2) := 0;
   w_ledger_banalce_prev    NUMERIC (22, 2) := 0;
   w_principal_banalce      NUMERIC (22, 2) := 0;
   w_interest_banalce       NUMERIC (22, 2) := 0;
   w_charge_banalce         NUMERIC (22, 2) := 0;
   w_cum_credit_sum         NUMERIC (22, 2) := 0;
   w_cum_debit_sum          NUMERIC (22, 2) := 0;
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
BEGIN
   FOR rec_gl_list
      IN (SELECT last_transaction_date, last_balance_update
            FROM finance_cash_and_bank_ledger
           WHERE     branch_code = p_branch_code
                 AND gl_code = p_gl_code
                 AND NOT is_balance_updated)
   LOOP
      w_calculate_date := rec_gl_list.last_balance_update;

      /*
      As we are calculating contra ledger balance, hence here debit and credit reversal working
      */

      FOR rec_date_list
         IN (  SELECT transaction_date,
                      contra_gl_code,
                      COALESCE (SUM (debit_amount), 0.00) total_debit_amount,
                      COALESCE (sum (credit_amount), 0.00) total_credit_amount
                 FROM (SELECT transaction_date,
                              contra_gl_code,
                              (CASE
                                  WHEN tran_debit_credit = 'C' THEN tran_amount
                                  ELSE 0
                               END) debit_amount,
                              (CASE
                                  WHEN tran_debit_credit = 'D' THEN tran_amount
                                  ELSE 0
                               END) credit_amount
                         FROM finance_transaction_details S
                        WHERE     tran_gl_code = p_gl_code
                              AND s.cancel_by IS NULL
                              AND s.auth_by IS NOT NULL
                              AND acbrn_code = p_branch_code
                              AND transaction_date >
                                  rec_gl_list.last_balance_update - 1) T
             GROUP BY transaction_date, contra_gl_code
             ORDER BY transaction_date, contra_gl_code)
      LOOP
         w_calculate_date := rec_date_list.transaction_date;
         w_total_credit_sum := rec_date_list.total_credit_amount;
         w_total_debit_sum := rec_date_list.total_debit_amount;

         BEGIN
            SELECT COALESCE (sum (cum_credit_sum), 0),
                   COALESCE (sum (cum_debit_sum), 0)
              INTO w_cum_credit_sum, w_cum_debit_sum
              FROM finance_led_rec_pay_bal_hist h,
                   (  SELECT branch_code,
                             max (transaction_date) last_transaction_date
                        FROM finance_led_rec_pay_bal_hist g
                       WHERE     g.gl_code = rec_date_list.contra_gl_code
                             AND g.branch_code = p_branch_code
                             AND g.transaction_date < w_calculate_date
                    GROUP BY branch_code) b
             WHERE     h.gl_code = rec_date_list.contra_gl_code
                   AND h.branch_code = p_branch_code
                   AND h.transaction_date = b.last_transaction_date
                   AND h.branch_code = b.branch_code;
         END;

         w_cum_credit_sum :=
              COALESCE (w_cum_credit_sum, 0.00)
            + rec_date_list.total_credit_amount;
         w_cum_debit_sum :=
              COALESCE (w_cum_debit_sum, 0.00)
            + rec_date_list.total_debit_amount;

         w_ledger_banalce := w_cum_credit_sum - w_cum_debit_sum;

         DELETE FROM
            finance_led_rec_pay_bal_hist
               WHERE     branch_code = p_branch_code
                     AND gl_code = rec_date_list.contra_gl_code
                     AND transaction_date = w_calculate_date;

         INSERT INTO finance_led_rec_pay_bal_hist (branch_code,
                                                   transaction_date,
                                                   gl_code,
                                                   total_debit_sum,
                                                   total_credit_sum,
                                                   cum_credit_sum,
                                                   cum_debit_sum,
                                                   gl_balance,
                                                   app_user_id,
                                                   app_data_time)
              VALUES (p_branch_code,
                      w_calculate_date,
                      rec_date_list.contra_gl_code,
                      COALESCE (w_total_debit_sum, 0.00),
                      COALESCE (w_total_credit_sum, 0.00),
                      COALESCE (w_cum_credit_sum, 0.00),
                      COALESCE (w_cum_debit_sum, 0.00),
                      COALESCE (w_ledger_banalce, 0.00),
                      'SYSTEM',
                      current_timestamp);
      END LOOP;

      UPDATE finance_cash_and_bank_ledger
         SET last_balance_update = w_calculate_date,
             is_balance_updated = TRUE
       WHERE branch_code = p_branch_code AND gl_code = p_gl_code;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_finance_glmonbal_hist
CREATE OR REPLACE FUNCTION fn_finance_glmonbal_hist(p_gl_code character, p_branch_code integer, p_ason_date date, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_gl_list                RECORD;
   rec_date_list              RECORD;
   w_current_business_day     DATE;
   w_calculate_date           DATE;
   w_total_debit_sum          NUMERIC (22, 2) := 0;
   w_total_credit_sum         NUMERIC (22, 2) := 0;
   w_ledger_banalce           NUMERIC (22, 2) := 0;
   w_ledger_banalce_prev      NUMERIC (22, 2) := 0;
   w_principal_banalce        NUMERIC (22, 2) := 0;
   w_interest_banalce         NUMERIC (22, 2) := 0;
   w_charge_banalce           NUMERIC (22, 2) := 0;
   w_cum_credit_sum           NUMERIC (22, 2) := 0;
   w_cum_debit_sum            NUMERIC (22, 2) := 0;
   w_status                   VARCHAR;
   w_errm                     VARCHAR;
   w_calculate_month          INTEGER;
   w_calculate_year           INTEGER;
   w_transaction_year_month   INTEGER;
   w_month_start_date         DATE;
   w_month_end_date           DATE;
BEGIN
   FOR rec_gl_list
      IN (SELECT branch_code,
                 gl_code,
                 total_debit_sum,
                 total_credit_sum,
                 gl_balance,
                 last_transaction_date,
                 last_balance_update,
                 last_monbal_update
            FROM finance_ledger_balance
           WHERE     branch_code = p_branch_code
                 AND gl_code = p_gl_code
                 AND NOT is_monbal_updated)
   LOOP
      IF TO_CHAR (rec_gl_list.last_monbal_update, 'MMYYYY') <>
         TO_CHAR (rec_gl_list.last_transaction_date, 'MMYYYY')
      THEN
         w_calculate_date :=
            CAST (
               date_trunc ('month', rec_gl_list.last_monbal_update) AS DATE);
      END IF;

      WHILE (w_calculate_date < rec_gl_list.last_transaction_date)
      LOOP
         w_month_end_date :=
            CAST (
                 date_trunc ('month', w_calculate_date)
               + INTERVAL '1 months'
               - INTERVAL '1 day'
                  AS DATE);

         w_month_start_date :=
            CAST (date_trunc ('month', w_calculate_date) AS DATE);

         w_calculate_month :=
            cast (TO_CHAR (w_month_end_date, 'MM') AS INTEGER);
         w_calculate_year :=
            cast (TO_CHAR (w_month_end_date, 'YYYY') AS INTEGER);
         w_transaction_year_month :=
            cast (TO_CHAR (w_month_end_date, 'YYYYMM') AS INTEGER);

         DELETE FROM
            finance_ledger_balmon_hist
               WHERE     branch_code = rec_gl_list.branch_code
                     AND gl_code = p_gl_code
                     AND transaction_month = w_calculate_month
                     AND transaction_year = w_calculate_year;

         INSERT INTO finance_ledger_balmon_hist (branch_code,
                                                 gl_code,
                                                 transaction_date,
                                                 transaction_month,
                                                 transaction_year,
                                                 transaction_year_month,
                                                 total_debit_sum,
                                                 total_credit_sum,
                                                 cum_credit_sum,
                                                 cum_debit_sum,
                                                 gl_balance,
                                                 app_user_id,
                                                 app_data_time)
            WITH
               gl_sum_bal
               AS
                  (  SELECT gl_code,
                            branch_code,
                            sum (total_debit_sum) total_debit_sum,
                            sum (total_credit_sum) total_credit_sum
                       FROM finance_ledger_balance_hist S
                      WHERE     gl_code = p_gl_code
                            AND branch_code = p_branch_code
                            AND transaction_date BETWEEN w_month_start_date
                                                     AND w_month_end_date
                   GROUP BY gl_code, branch_code),
               gl_balance
               AS
                  (  SELECT h.gl_code,
                            h.branch_code,
                            sum (gl_balance) gl_balance,
                            sum (cum_credit_sum) cum_credit_sum,
                            sum (cum_debit_sum) cum_debit_sum
                       FROM finance_ledger_balance_hist h,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) last_transaction_date
                                 FROM finance_ledger_balance_hist g
                                WHERE     g.gl_code = p_gl_code
                                      AND g.branch_code = p_branch_code
                                      AND g.transaction_date <= w_month_end_date
                             GROUP BY branch_code, gl_code) b
                      WHERE     h.gl_code = p_gl_code
                            AND h.branch_code = p_branch_code
                            AND h.transaction_date = b.last_transaction_date
                            AND h.branch_code = b.branch_code
                   GROUP BY h.gl_code, h.branch_code)
            SELECT s.branch_code,
                   s.gl_code,
                   w_month_end_date,
                   w_calculate_month,
                   w_calculate_year,
                   w_transaction_year_month,
                   total_debit_sum,
                   total_credit_sum,
                   cum_credit_sum,
                   cum_debit_sum,
                   gl_balance,
                   'SYSTEM',
                   current_timestamp
              FROM gl_sum_bal s, gl_balance b
             WHERE s.gl_code = b.gl_code AND s.branch_code = b.branch_code;

         w_calculate_date :=
            CAST (w_calculate_date + INTERVAL '1 month' AS DATE);
      END LOOP;

      UPDATE finance_ledger_balance
         SET last_monbal_update = rec_gl_list.last_transaction_date,
             is_monbal_updated = TRUE
       WHERE branch_code = rec_gl_list.branch_code AND gl_code = p_gl_code;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_finance_glmonbal_recpay_hist
CREATE OR REPLACE FUNCTION fn_finance_glmonbal_recpay_hist(p_gl_code character, p_branch_code integer, p_ason_date date, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_gl_list                RECORD;
   rec_date_list              RECORD;
   w_current_business_day     DATE;
   w_calculate_date           DATE;
   w_total_debit_sum          NUMERIC (22, 2) := 0;
   w_total_credit_sum         NUMERIC (22, 2) := 0;
   w_ledger_banalce           NUMERIC (22, 2) := 0;
   w_ledger_banalce_prev      NUMERIC (22, 2) := 0;
   w_principal_banalce        NUMERIC (22, 2) := 0;
   w_interest_banalce         NUMERIC (22, 2) := 0;
   w_charge_banalce           NUMERIC (22, 2) := 0;
   w_cum_credit_sum           NUMERIC (22, 2) := 0;
   w_cum_debit_sum            NUMERIC (22, 2) := 0;
   w_status                   VARCHAR;
   w_errm                     VARCHAR;
   w_calculate_month          INTEGER;
   w_calculate_year           INTEGER;
   w_transaction_year_month   INTEGER;
   w_month_start_date         DATE;
   w_month_end_date           DATE;
BEGIN
   FOR rec_gl_list
      IN (SELECT branch_code,
                 gl_code,
                 total_debit_sum,
                 total_credit_sum,
                 gl_balance,
                 last_transaction_date,
                 last_balance_update,
                 last_monbal_recpay_update
            FROM finance_ledger_balance
           WHERE     branch_code = p_branch_code
                 AND gl_code = p_gl_code
                 AND NOT is_monbal_recpay_updated)
   LOOP
      IF TO_CHAR (rec_gl_list.last_monbal_recpay_update, 'MMYYYY') <>
         TO_CHAR (rec_gl_list.last_transaction_date, 'MMYYYY')
      THEN
         w_calculate_date :=
            CAST (
               date_trunc ('month', rec_gl_list.last_monbal_recpay_update)
                  AS DATE);
      END IF;

      WHILE (w_calculate_date < rec_gl_list.last_transaction_date)
      LOOP
         w_month_end_date :=
            CAST (
                 date_trunc ('month', w_calculate_date)
               + INTERVAL '1 months'
               - INTERVAL '1 day'
                  AS DATE);

         w_month_start_date :=
            CAST (date_trunc ('month', w_calculate_date) AS DATE);

         w_calculate_month :=
            cast (TO_CHAR (w_month_end_date, 'MM') AS INTEGER);
         w_calculate_year :=
            cast (TO_CHAR (w_month_end_date, 'YYYY') AS INTEGER);
         w_transaction_year_month :=
            cast (TO_CHAR (w_month_end_date, 'YYYYMM') AS INTEGER);

         DELETE FROM
            finance_led_rec_pay_balmon_hist
               WHERE     branch_code = rec_gl_list.branch_code
                     AND gl_code = p_gl_code
                     AND transaction_month = w_calculate_month
                     AND transaction_year = w_calculate_year;

         INSERT INTO finance_led_rec_pay_balmon_hist (branch_code,
                                                      gl_code,
                                                      transaction_date,
                                                      transaction_month,
                                                      transaction_year,
                                                      transaction_year_month,
                                                      total_debit_sum,
                                                      total_credit_sum,
                                                      cum_credit_sum,
                                                      cum_debit_sum,
                                                      gl_balance,
                                                      app_user_id,
                                                      app_data_time)
            WITH
               gl_sum_bal
               AS
                  (  SELECT gl_code,
                            branch_code,
                            sum (total_debit_sum) total_debit_sum,
                            sum (total_credit_sum) total_credit_sum
                       FROM finance_led_rec_pay_bal_hist S
                      WHERE     gl_code = p_gl_code
                            AND branch_code = p_branch_code
                            AND transaction_date BETWEEN w_month_start_date
                                                     AND w_month_end_date
                   GROUP BY gl_code, branch_code),
               gl_balance
               AS
                  (  SELECT h.gl_code,
                            h.branch_code,
                            sum (gl_balance) gl_balance,
                            sum (cum_credit_sum) cum_credit_sum,
                            sum (cum_debit_sum) cum_debit_sum
                       FROM finance_led_rec_pay_bal_hist h,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) last_transaction_date
                                 FROM finance_led_rec_pay_bal_hist g
                                WHERE     g.gl_code = p_gl_code
                                      AND g.branch_code = p_branch_code
                                      AND g.transaction_date <= w_month_end_date
                             GROUP BY branch_code, gl_code) b
                      WHERE     h.gl_code = p_gl_code
                            AND h.branch_code = p_branch_code
                            AND h.transaction_date = b.last_transaction_date
                            AND h.branch_code = b.branch_code
                   GROUP BY h.gl_code, h.branch_code)
            SELECT s.branch_code,
                   s.gl_code,
                   w_month_end_date,
                   w_calculate_month,
                   w_calculate_year,
                   w_transaction_year_month,
                   total_debit_sum,
                   total_credit_sum,
                   cum_credit_sum,
                   cum_debit_sum,
                   gl_balance,
                   'SYSTEM',
                   current_timestamp
              FROM gl_sum_bal s, gl_balance b
             WHERE s.gl_code = b.gl_code AND s.branch_code = b.branch_code;

         w_calculate_date :=
            CAST (w_calculate_date + INTERVAL '1 month' AS DATE);
      END LOOP;

      UPDATE finance_ledger_balance
         SET last_monbal_recpay_update = rec_gl_list.last_transaction_date,
             is_monbal_recpay_updated = TRUE
       WHERE branch_code = rec_gl_list.branch_code AND gl_code = p_gl_code;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_finance_ibrtran_post
CREATE OR REPLACE FUNCTION fn_finance_ibrtran_post(p_transaction_id character, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_current_business_day   DATE;
   rec_tran_list            RECORD;
   w_tran_type              VARCHAR := '0';
   w_tran_ac_number         VARCHAR := '0';
   w_tran_gl_code           VARCHAR := '0';
   w_contra_gl_code         VARCHAR := '0';
   w_cash_transaction       BOOLEAN;
   w_total_leg              INTEGER;
   w_tran_amount            NUMERIC (22, 2) := 0;
   w_principal_amount       NUMERIC (22, 2) := 0;
   w_charge_amount          NUMERIC (22, 2) := 0;
   w_interest_amount        NUMERIC (22, 2) := 0;
   w_serial_no              INTEGER := 0;
   w_day_serial_no          INTEGER := 0;
   w_debit_credit           VARCHAR;
   w_tran_reference         VARCHAR;
   w_batch_number           INTEGER;
   w_ibr_gl_code            VARCHAR := '0';
   w_branch_code            INTEGER := 0;
   w_acbrn_code             INTEGER := 0;
   w_tran_narration         VARCHAR := 0;
   w_transaction_date       DATE;
BEGIN
   SELECT inter_branch_ledger
     INTO w_ibr_gl_code
     FROM finance_application_settings;

   IF w_ibr_gl_code IS NULL
   THEN
      RAISE EXCEPTION USING MESSAGE = 'Invalid IBR GL Configuration';
   END IF;

   FOR rec_tran_list IN (SELECT org_branch_code,
                                res_branch_code,
                                transaction_date,
                                org_gl_code,
                                res_gl_code,
                                tran_amount,
                                cancel_amount,
                                transaction_narration,
                                app_user_id,
                                transaction_id,
                                tran_status,
                                cancel_by,
                                auth_by
                           FROM finance_transaction_ibr
                          WHERE transaction_id = p_transaction_id)
   LOOP
      w_tran_amount := rec_tran_list.tran_amount;
      w_branch_code := rec_tran_list.res_branch_code;
      w_transaction_date := rec_tran_list.transaction_date;

      IF w_tran_amount <= 0
      THEN
         RAISE EXCEPTION
         USING MESSAGE = 'Transaction amount can not be Zero or Negative!';
      END IF;

      IF rec_tran_list.org_gl_code IS NULL
      THEN
         RAISE EXCEPTION USING MESSAGE = 'Orginating Ledger is Null!';
      END IF;

      IF rec_tran_list.res_gl_code IS NULL
      THEN
         RAISE EXCEPTION USING MESSAGE = 'Responding Ledger is Null!';
      END IF;

      IF rec_tran_list.cancel_by IS NOT NULL
      THEN
         RAISE EXCEPTION USING MESSAGE = 'Transaction already Canceled!';
      END IF;

      IF rec_tran_list.auth_by IS NOT NULL
      THEN
         RAISE EXCEPTION USING MESSAGE = 'Transaction already Authorized!';
      END IF;

      --- Credit Orginating Branch Ledger
      w_serial_no := w_serial_no + 1;
      w_tran_ac_number := '0';
      w_tran_gl_code := rec_tran_list.org_gl_code;
      w_contra_gl_code := w_ibr_gl_code;
      w_tran_type := 'IBR_POST';
      w_tran_amount := rec_tran_list.tran_amount;
      w_debit_credit := 'C';
      w_tran_narration :=
         'IBR Transaction ' || rec_tran_list.transaction_narration;
      w_tran_reference := rec_tran_list.transaction_id;
      w_acbrn_code := rec_tran_list.org_branch_code;

      INSERT INTO finance_transaction_table (branch_code,
                                             acbrn_code,
                                             transaction_date,
                                             batch_serial,
                                             account_number,
                                             tran_gl_code,
                                             contra_gl_code,
                                             tran_debit_credit,
                                             tran_type,
                                             tran_amount,
                                             available_balance,
                                             tran_person_phone,
                                             tran_person_name,
                                             tran_document_prefix,
                                             tran_document_number,
                                             tran_sign_verified,
                                             system_posted_tran,
                                             transaction_narration,
                                             app_user_id,
                                             app_data_time)
           VALUES (w_branch_code,
                   w_acbrn_code,
                   w_transaction_date,
                   w_serial_no,
                   w_tran_ac_number,
                   w_tran_gl_code,
                   w_contra_gl_code,
                   w_debit_credit,
                   w_tran_type,
                   w_tran_amount,
                   0,
                   '',
                   '',
                   NULL,
                   w_tran_reference,
                   FALSE,
                   TRUE,
                   w_tran_narration,
                   p_app_user_id,
                   current_timestamp);


      --- Debit Orginating Branch IBR Ledger
      w_serial_no := w_serial_no + 1;
      w_tran_ac_number := '0';
      w_tran_gl_code := w_ibr_gl_code;
      w_contra_gl_code := rec_tran_list.org_gl_code;
      w_tran_type := 'IBR_POST';
      w_tran_amount := rec_tran_list.tran_amount;
      w_debit_credit := 'D';
      w_tran_narration :=
         'IBR Transaction ' || rec_tran_list.transaction_narration;
      w_tran_reference := rec_tran_list.transaction_id;
      w_acbrn_code := rec_tran_list.org_branch_code;

      INSERT INTO finance_transaction_table (branch_code,
                                             acbrn_code,
                                             transaction_date,
                                             batch_serial,
                                             account_number,
                                             tran_gl_code,
                                             contra_gl_code,
                                             tran_debit_credit,
                                             tran_type,
                                             tran_amount,
                                             available_balance,
                                             tran_person_phone,
                                             tran_person_name,
                                             tran_document_prefix,
                                             tran_document_number,
                                             tran_sign_verified,
                                             system_posted_tran,
                                             transaction_narration,
                                             app_user_id,
                                             app_data_time)
           VALUES (w_branch_code,
                   w_acbrn_code,
                   w_transaction_date,
                   w_serial_no,
                   w_tran_ac_number,
                   w_tran_gl_code,
                   w_contra_gl_code,
                   w_debit_credit,
                   w_tran_type,
                   w_tran_amount,
                   0,
                   '',
                   '',
                   NULL,
                   w_tran_reference,
                   FALSE,
                   TRUE,
                   w_tran_narration,
                   p_app_user_id,
                   current_timestamp);


      --- Credit Respinding Branch IBR Ledger
      w_serial_no := w_serial_no + 1;
      w_tran_ac_number := '0';
      w_tran_gl_code := w_ibr_gl_code;
      w_contra_gl_code := rec_tran_list.res_gl_code;
      w_tran_type := 'IBR_POST';
      w_tran_amount := rec_tran_list.tran_amount;
      w_debit_credit := 'C';
      w_tran_narration :=
         'IBR Transaction ' || rec_tran_list.transaction_narration;
      w_tran_reference := rec_tran_list.transaction_id;
      w_acbrn_code := rec_tran_list.res_branch_code;

      INSERT INTO finance_transaction_table (branch_code,
                                             acbrn_code,
                                             transaction_date,
                                             batch_serial,
                                             account_number,
                                             tran_gl_code,
                                             contra_gl_code,
                                             tran_debit_credit,
                                             tran_type,
                                             tran_amount,
                                             available_balance,
                                             tran_person_phone,
                                             tran_person_name,
                                             tran_document_prefix,
                                             tran_document_number,
                                             tran_sign_verified,
                                             system_posted_tran,
                                             transaction_narration,
                                             app_user_id,
                                             app_data_time)
           VALUES (w_branch_code,
                   w_acbrn_code,
                   w_transaction_date,
                   w_serial_no,
                   w_tran_ac_number,
                   w_tran_gl_code,
                   w_contra_gl_code,
                   w_debit_credit,
                   w_tran_type,
                   w_tran_amount,
                   0,
                   '',
                   '',
                   NULL,
                   w_tran_reference,
                   FALSE,
                   TRUE,
                   w_tran_narration,
                   p_app_user_id,
                   current_timestamp);

      --- Debit Respinding Branch Ledger
      w_serial_no := w_serial_no + 1;
      w_tran_ac_number := '0';
      w_tran_gl_code := rec_tran_list.res_gl_code;
      w_contra_gl_code := w_ibr_gl_code;
      w_tran_type := 'IBR_POST';
      w_tran_amount := rec_tran_list.tran_amount;
      w_debit_credit := 'D';
      w_tran_narration :=
         'IBR Transaction ' || rec_tran_list.transaction_narration;
      w_tran_reference := rec_tran_list.transaction_id;
      w_acbrn_code := rec_tran_list.res_branch_code;

      INSERT INTO finance_transaction_table (branch_code,
                                             acbrn_code,
                                             transaction_date,
                                             batch_serial,
                                             account_number,
                                             tran_gl_code,
                                             contra_gl_code,
                                             tran_debit_credit,
                                             tran_type,
                                             tran_amount,
                                             available_balance,
                                             tran_person_phone,
                                             tran_person_name,
                                             tran_document_prefix,
                                             tran_document_number,
                                             tran_sign_verified,
                                             system_posted_tran,
                                             transaction_narration,
                                             app_user_id,
                                             app_data_time)
           VALUES (w_branch_code,
                   w_acbrn_code,
                   w_transaction_date,
                   w_serial_no,
                   w_tran_ac_number,
                   w_tran_gl_code,
                   w_contra_gl_code,
                   w_debit_credit,
                   w_tran_type,
                   w_tran_amount,
                   0,
                   '',
                   '',
                   NULL,
                   w_tran_reference,
                   FALSE,
                   TRUE,
                   w_tran_narration,
                   p_app_user_id,
                   current_timestamp);
   END LOOP;

   BEGIN
      SELECT *
        INTO w_status, w_errm, w_batch_number
        FROM fn_finance_post_tran (w_branch_code,
                                   p_app_user_id,
                                   'IBR_POST',
                                   w_transaction_date,
                                   'Inter Branch Fund Transfer',
                                   'IBR_POST');

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      ELSE
         BEGIN
            UPDATE finance_transaction_ibr
               SET tran_status = 'A',
                   batch_number = w_batch_number,
                   auth_by = p_app_user_id,
                   auth_on = current_timestamp
             WHERE transaction_id = p_transaction_id;
         END;
      END IF;
   END;

   o_status := 'S';
   o_errm := w_batch_number;
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_post_cash_tran
CREATE OR REPLACE FUNCTION fn_finance_post_cash_tran(p_branch_code integer, p_app_user_id character, p_transaction_type character, p_transaction_ledger character, p_tran_date date, p_tran_narration character, p_receive_payment character, p_tran_source character, OUT o_status character, OUT o_errm character, OUT o_batch_number character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_error_message         VARCHAR;
   w_batch_number          INTEGER;
   w_check                 BOOLEAN;
   w_account_number        VARCHAR := '0';
   w_transaction_date      DATE;
   TRAN_DATA               RECORD;
   w_tran_gl_code          VARCHAR := '0';
   w_contra_gl_code        VARCHAR := '0';
   w_cash_transaction      BOOLEAN;
   w_total_leg             INTEGER;
   w_total_debit_amount    NUMERIC (22, 2) := 0;
   w_total_credit_amount   NUMERIC (22, 2) := 0;
   w_available_balance     NUMERIC (22, 2) := 0;
   w_tran_amount           NUMERIC (22, 2) := 0;
   w_batch_serial          INTEGER := 0;
   w_day_serial_no         INTEGER := 0;
   w_tran_debit_credit     VARCHAR;
   w_status                VARCHAR;
   w_errm                  VARCHAR;
BEGIN
     SELECT count (batch_serial) + 1
               batch_serial,
            SUM (
               (CASE WHEN tran_debit_credit = 'D' THEN tran_amount ELSE 0 END))
               debit_amount,
            SUM (
               (CASE WHEN tran_debit_credit = 'C' THEN tran_amount ELSE 0 END))
               credit_amount
       INTO w_batch_serial, w_total_debit_amount, w_total_credit_amount
       FROM finance_transaction_table S
      WHERE S.branch_code = p_branch_code AND S.app_user_id = p_app_user_id
   ORDER BY batch_serial;

   BEGIN
      SELECT cash_gl_code
        INTO w_tran_gl_code
        FROM appauth_user_settings
       WHERE app_user_id = p_app_user_id;
   END;

   IF w_batch_serial > 0
   THEN
      FOR TRAN_DATA
         IN (  SELECT tran_gl_code,
                      account_number,
                      count (batch_serial) batch_serial,
                      SUM (
                         (CASE
                             WHEN tran_debit_credit = 'D' THEN tran_amount
                             ELSE 0
                          END)) debit_amount,
                      SUM (
                         (CASE
                             WHEN tran_debit_credit = 'C' THEN tran_amount
                             ELSE 0
                          END)) credit_amount
                 FROM finance_transaction_table S
                WHERE S.app_user_id = p_app_user_id
             GROUP BY S.tran_gl_code, s.account_number
             ORDER BY batch_serial)
      LOOP
         w_batch_serial := TRAN_DATA.batch_serial + 1;
         w_account_number := TRAN_DATA.account_number;

         IF TRAN_DATA.debit_amount > 0.00
         THEN
            w_tran_debit_credit := 'C';
            w_tran_amount := TRAN_DATA.debit_amount;
         ELSE
            w_tran_debit_credit := 'D';
            w_tran_amount := TRAN_DATA.credit_amount;
         END IF;

         IF w_account_number != '0'
         THEN
            BEGIN
               SELECT account_ledger_code
                 INTO STRICT w_contra_gl_code
                 FROM finance_accounts_balance
                WHERE account_number = w_account_number;
            EXCEPTION
               WHEN NO_DATA_FOUND
               THEN
                  RAISE EXCEPTION USING MESSAGE = 'Invalid Account Number!';
            END;

            w_account_number := '0';
         ---RAISE EXCEPTION USING MESSAGE = w_contra_gl_code;
         ELSE
            w_contra_gl_code := TRAN_DATA.tran_gl_code;
         END IF;

         IF w_tran_amount > 0
         THEN
            INSERT INTO finance_transaction_table (branch_code,
                                                   transaction_date,
                                                   batch_serial,
                                                   account_number,
                                                   tran_gl_code,
                                                   contra_gl_code,
                                                   tran_debit_credit,
                                                   tran_type,
                                                   tran_amount,
                                                   available_balance,
                                                   tran_person_phone,
                                                   tran_person_name,
                                                   tran_document_prefix,
                                                   tran_document_number,
                                                   tran_sign_verified,
                                                   system_posted_tran,
                                                   transaction_narration,
                                                   app_user_id,
                                                   app_data_time)
                 VALUES (p_branch_code,
                         p_tran_date,
                         w_batch_serial,
                         w_account_number,
                         p_transaction_ledger,
                         w_contra_gl_code,
                         w_tran_debit_credit,
                         p_transaction_type,
                         w_tran_amount,
                         0.00,
                         NULL,
                         NULL,
                         NULL,
                         NULL,
                         FALSE,
                         FALSE,
                         p_tran_narration,
                         p_app_user_id,
                         current_timestamp);
         END IF;
      END LOOP;

      SELECT *
        INTO w_status, w_errm, w_batch_number
        FROM fn_finance_post_tran (p_branch_code,
                                   p_app_user_id,
                                   p_transaction_type,
                                   p_tran_date,
                                   p_tran_narration,
                                   p_tran_source);

      IF w_tran_gl_code = p_transaction_ledger
      THEN
         BEGIN
            SELECT COALESCE (max (batch_number) + 1, 1)
             INTO w_day_serial_no
             FROM finance_cash_transaction
            WHERE     branch_code = p_branch_code
                  AND app_user_id = p_app_user_id
                  AND transaction_date = p_tran_date;

            INSERT INTO finance_cash_transaction (branch_code,
                                                  transaction_date,
                                                  batch_number,
                                                  day_serial_no,
                                                  receive_payment,
                                                  transaction_amount,
                                                  transaction_narration,
                                                  auth_by,
                                                  auth_on,
                                                  cancel_by,
                                                  cancel_on,
                                                  app_user_id,
                                                  app_data_time)
                 VALUES (p_branch_code,
                         p_tran_date,
                         w_batch_number,
                         w_day_serial_no,
                         p_receive_payment,
                         w_tran_amount,
                         p_tran_narration,
                         p_app_user_id,
                         current_timestamp,
                         NULL,
                         NULL,
                         p_app_user_id,
                         current_timestamp);
         END;
      END IF;

      o_batch_number := w_batch_number;
      o_status := w_status;
      o_errm := w_errm;
   END IF;
END;
$$;

-- fn_finance_post_tran
CREATE OR REPLACE FUNCTION fn_finance_post_tran(p_branch_code integer, p_app_user_id character, p_transaction_type character, p_tran_date date, p_tran_narration character, p_tran_source character, OUT o_status character, OUT o_errm character, OUT o_batch_number character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_error_message             VARCHAR;
   w_batch_number              INTEGER;
   w_check                     BOOLEAN;
   w_account_number            VARCHAR := '0';
   w_transaction_date          DATE;
   w_last_balance_update       DATE;
   w_last_transaction_date     DATE;
   w_last_monbal_update        DATE;
   TRAN_DATA                   RECORD;
   w_tran_gl_code              VARCHAR := '0';
   w_cash_transaction          BOOLEAN;
   w_total_leg                 INTEGER;
   w_total_debit_amount        NUMERIC (22, 2) := 0;
   w_total_credit_amount       NUMERIC (22, 2) := 0;
   w_available_balance         NUMERIC (22, 2) := 0;
   w_new_credit_balance        NUMERIC (22, 2) := 0;
   w_new_debit_balance         NUMERIC (22, 2) := 0;
   w_new_available_balance     NUMERIC (22, 2) := 0;
   w_daily_credit_limit        NUMERIC (22, 2) := 0;
   w_daily_debit_limit         NUMERIC (22, 2) := 0;
   w_batch_serial              INTEGER := 0;
   w_status                    VARCHAR;
   w_errm                      VARCHAR;
   w_credit_limit              NUMERIC (22, 2) := 0;
   w_system_posted_tran        BOOL := FALSE;
   w_counter                   INTEGER := 0;
   w_branch_code               INTEGER := 0;
   w_cash_gl_code              VARCHAR;
   w_cash_user_id              VARCHAR;
   w_last_transaction_credit   DATE;
   w_last_transaction_debit    DATE;
BEGIN
   BEGIN
      SELECT COUNT (*)
        INTO w_total_leg
        FROM finance_transaction_table S
       WHERE S.app_user_id = p_app_user_id;
   END;

   IF w_total_leg = 0
   THEN
      w_status := 'E';
      w_errm := 'Nothing to Post.';
      RAISE EXCEPTION USING MESSAGE = w_errm;
   END IF;

   BEGIN
      SELECT COALESCE (max (batch_number) + 1, 1)
        INTO w_batch_number
        FROM finance_transaction_master
       WHERE branch_code = p_branch_code AND transaction_date = p_tran_date;
   END;

   BEGIN
      SELECT daily_credit_limit,
             daily_debit_limit,
             branch_code,
             cash_gl_code
        INTO w_daily_credit_limit,
             w_daily_debit_limit,
             w_branch_code,
             w_cash_gl_code
        FROM appauth_user_settings
       WHERE app_user_id = p_app_user_id;
   END;

   FOR TRAN_DATA
      IN (  SELECT branch_code,
                   COALESCE (acbrn_code, branch_code) acbrn_code,
                   transaction_date,
                   batch_serial,
                   account_number,
                   tran_gl_code,
                   contra_gl_code,
                   tran_debit_credit,
                   tran_type,
                   tran_amount,
                   COALESCE (principal_amount, 0.00) principal_amount,
                   COALESCE (profit_amount, 0.00) profit_amount,
                   COALESCE (charge_amount, 0.00) charge_amount,
                   (CASE
                       WHEN tran_debit_credit = 'D' THEN -tran_amount
                       ELSE tran_amount
                    END) balance_amount,
                   (CASE
                       WHEN tran_debit_credit = 'D' THEN tran_amount
                       ELSE 0
                    END) debit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'C' THEN tran_amount
                       ELSE 0
                    END) credit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'D'
                       THEN
                          COALESCE (principal_amount, 0.00)
                       ELSE
                          0
                    END) principal_debit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'C'
                       THEN
                          COALESCE (principal_amount, 0.00)
                       ELSE
                          0
                    END) principal_credit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'D'
                       THEN
                          COALESCE (profit_amount, 0.00)
                       ELSE
                          0
                    END) profit_debit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'C'
                       THEN
                          COALESCE (profit_amount, 0.00)
                       ELSE
                          0
                    END) profit_credit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'D'
                       THEN
                          COALESCE (charge_amount, 0.00)
                       ELSE
                          0
                    END) charge_debit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'C'
                       THEN
                          COALESCE (charge_amount, 0.00)
                       ELSE
                          0
                    END) charge_credit_amount,
                   charge_code,
                   available_balance,
                   tran_document_prefix,
                   tran_document_number,
                   tran_person_phone,
                   tran_person_name,
                   tran_sign_verified,
                   system_posted_tran,
                   transaction_narration,
                   app_user_id,
                   app_data_time
              FROM finance_transaction_table S
             WHERE S.app_user_id = p_app_user_id
          ORDER BY batch_serial)
   LOOP
      w_account_number := TRAN_DATA.account_number;
      w_transaction_date := TRAN_DATA.transaction_date;
      w_tran_gl_code := TRAN_DATA.tran_gl_code;
      w_total_debit_amount := w_total_debit_amount + TRAN_DATA.debit_amount;
      w_total_credit_amount :=
         w_total_credit_amount + TRAN_DATA.credit_amount;
      w_batch_serial := w_batch_serial + 1;

      w_last_balance_update := NULL;
      w_last_transaction_date := NULL;

      IF w_account_number != '0'
      THEN
         BEGIN
            SELECT account_ledger_code
              INTO STRICT w_tran_gl_code
              FROM finance_accounts_balance
             WHERE account_number = w_account_number;
         EXCEPTION
            WHEN NO_DATA_FOUND
            THEN
               RAISE EXCEPTION USING MESSAGE = 'Invalid Account Number!';
         END;
      END IF;

      IF     COALESCE (TRAN_DATA.account_number, '0') = '0'
         AND COALESCE (TRAN_DATA.tran_gl_code, '0') = '0'
      THEN
         RAISE EXCEPTION
         USING MESSAGE =
                  'Posting Error Both ledger code and phone number can not be Zero!';
      END IF;

      IF     TRAN_DATA.tran_debit_credit = 'D'
         AND TRAN_DATA.debit_amount > w_daily_debit_limit
      THEN
         RAISE EXCEPTION
         USING MESSAGE =
                     'Your Transaction Limit '
                  || w_daily_debit_limit
                  || ' Will be Exceeded for This Transaction!';
      END IF;

      IF     TRAN_DATA.tran_debit_credit = 'C'
         AND TRAN_DATA.credit_amount > w_daily_credit_limit
      THEN
         RAISE EXCEPTION
         USING MESSAGE =
                     'Your Transaction Limit '
                  || w_daily_credit_limit
                  || ' Will be Exceeded for This Transaction!';
      END IF;

      IF w_tran_gl_code != '0'
      THEN
         BEGIN
            SELECT gl_code
              INTO STRICT w_tran_gl_code
              FROM finance_general_ledger
             WHERE gl_code = w_tran_gl_code;
         EXCEPTION
            WHEN NO_DATA_FOUND
            THEN
               RAISE EXCEPTION
               USING MESSAGE =
                           'Posting Error Invalid Ledger Code! '
                        || w_tran_gl_code;
         END;

         BEGIN
            SELECT gl_balance,
                   COALESCE (last_balance_update, w_transaction_date)
                      last_balance_update,
                   COALESCE (last_transaction_date, w_transaction_date)
                      last_transaction_date,
                   COALESCE (last_monbal_update, w_transaction_date)
                      last_monbal_update
              INTO STRICT w_available_balance,
                          w_last_balance_update,
                          w_last_transaction_date,
                          w_last_monbal_update
              FROM finance_ledger_balance
             WHERE     branch_code = TRAN_DATA.acbrn_code
                   AND gl_code = w_tran_gl_code;

            w_last_balance_update :=
               LEAST (w_last_balance_update, w_transaction_date);
            w_last_transaction_date :=
               GREATEST (w_last_transaction_date, w_transaction_date);
            w_last_monbal_update :=
               LEAST (w_last_monbal_update, w_transaction_date);

            UPDATE finance_ledger_balance
               SET gl_balance = gl_balance + TRAN_DATA.balance_amount,
                   total_debit_sum = total_debit_sum + TRAN_DATA.debit_amount,
                   total_credit_sum =
                      total_credit_sum + TRAN_DATA.credit_amount,
                   last_balance_update = w_last_balance_update,
                   last_transaction_date = w_last_transaction_date,
                   last_monbal_update = w_last_monbal_update,
                   is_balance_updated = FALSE,
                   is_monbal_updated = FALSE,
                   is_monbal_recpay_updated = FALSE
             WHERE     branch_code = TRAN_DATA.acbrn_code
                   AND gl_code = w_tran_gl_code;

            UPDATE finance_cash_and_bank_ledger
               SET last_balance_update = w_last_balance_update,
                   last_transaction_date = w_last_transaction_date,
                   is_balance_updated = FALSE
             WHERE     branch_code = TRAN_DATA.acbrn_code
                   AND gl_code = w_tran_gl_code;

            w_available_balance :=
               w_available_balance + TRAN_DATA.balance_amount;
         EXCEPTION
            WHEN NO_DATA_FOUND
            THEN
               INSERT INTO finance_ledger_balance (branch_code,
                                                   gl_code,
                                                   last_transaction_date,
                                                   last_balance_update,
                                                   is_balance_updated,
                                                   is_monbal_updated,
                                                   is_monbal_recpay_updated,
                                                   total_debit_sum,
                                                   total_credit_sum,
                                                   gl_balance,
                                                   unauth_debit_sum,
                                                   unauth_credit_sum,
                                                   transfer_debit_sum,
                                                   transfer_credit_sum,
                                                   auth_by,
                                                   auth_on,
                                                   cancel_by,
                                                   cancel_on,
                                                   app_user_id,
                                                   app_data_time)
                    VALUES (TRAN_DATA.acbrn_code,
                            w_tran_gl_code,
                            w_transaction_date,
                            w_transaction_date,
                            FALSE,
                            FALSE,
                            FALSE,
                            TRAN_DATA.debit_amount,
                            TRAN_DATA.credit_amount,
                            TRAN_DATA.balance_amount,
                            0.00,
                            0.00,
                            0.00,
                            0.00,
                            NULL,
                            NULL,
                            NULL,
                            NULL,
                            p_app_user_id,
                            current_timestamp);

               w_available_balance := TRAN_DATA.balance_amount;
         END;
      END IF;

      IF TRAN_DATA.system_posted_tran
      THEN
         w_system_posted_tran := TRUE;
      END IF;

      IF w_account_number != '0'
      THEN
         BEGIN
            SELECT COALESCE (account_balance, 0),
                   COALESCE (credit_limit, 0),
                   COALESCE (last_balance_update, w_transaction_date)
                      last_balance_update,
                   COALESCE (last_transaction_date, w_transaction_date)
                      last_transaction_date,
                   COALESCE (last_monbal_update, w_transaction_date)
                      last_monbal_update,
                   last_transaction_credit,
                   last_transaction_debit
              INTO STRICT w_available_balance,
                          w_credit_limit,
                          w_last_balance_update,
                          w_last_transaction_date,
                          w_last_monbal_update,
                          w_last_transaction_credit,
                          w_last_transaction_debit
              FROM finance_accounts_balance
             WHERE account_number = w_account_number;
         EXCEPTION
            WHEN NO_DATA_FOUND
            THEN
               RAISE EXCEPTION
               USING MESSAGE = 'Invalid Account Number !' || w_account_number;
         END;


         IF TRAN_DATA.tran_debit_credit = 'C'
         THEN
            w_last_transaction_credit :=
               GREATEST (w_last_transaction_credit, w_transaction_date);
         END IF;

         IF TRAN_DATA.tran_debit_credit = 'D'
         THEN
            w_last_transaction_debit :=
               GREATEST (w_last_transaction_debit, w_transaction_date);
         END IF;

         w_last_transaction_date :=
            GREATEST (w_last_transaction_date, w_transaction_date);
         w_last_balance_update :=
            least (w_last_balance_update, w_transaction_date);
         w_last_monbal_update :=
            LEAST (w_last_monbal_update, w_transaction_date);

         UPDATE finance_accounts_balance
            SET account_balance = account_balance + TRAN_DATA.balance_amount,
                total_debit_amount =
                   total_debit_amount + TRAN_DATA.debit_amount,
                total_credit_amount =
                   total_credit_amount + TRAN_DATA.credit_amount,
                principal_debit =
                   principal_debit + TRAN_DATA.principal_debit_amount,
                principal_credit =
                   principal_credit + TRAN_DATA.principal_credit_amount,
                profit_debit = profit_debit + TRAN_DATA.profit_debit_amount,
                profit_credit =
                   profit_credit + TRAN_DATA.profit_credit_amount,
                charge_debit = charge_debit + TRAN_DATA.charge_debit_amount,
                charge_credit =
                   charge_credit + TRAN_DATA.charge_credit_amount,
                last_balance_update = w_last_balance_update,
                last_transaction_date = w_last_transaction_date,
                last_monbal_update = w_last_monbal_update,
                is_balance_updated = FALSE,
                last_transaction_debit = w_last_transaction_debit,
                last_transaction_credit = w_last_transaction_credit
          WHERE account_number = w_account_number;

         BEGIN
            SELECT sum (tran_amount)
             INTO w_new_credit_balance
             FROM finance_transaction_table S
            WHERE     S.branch_code = p_branch_code
                  AND S.app_user_id = p_app_user_id
                  AND s.account_number = w_account_number
                  AND s.tran_debit_credit = 'C';
         END;

         BEGIN
            SELECT sum (tran_amount)
             INTO w_new_debit_balance
             FROM finance_transaction_table S
            WHERE     S.branch_code = p_branch_code
                  AND S.app_user_id = p_app_user_id
                  AND s.account_number = w_account_number
                  AND s.tran_debit_credit = 'D';
         END;

         w_new_available_balance :=
            w_new_credit_balance - w_new_debit_balance;

         -- w_errm:= w_available_balance||' . '||TRAN_DATA.tran_amount||TRAN_DATA.tran_debit_credit||' . '||w_credit_limit;
         -- w_status := 'E';
         -- RAISE EXCEPTION USING MESSAGE = w_errm;

         IF     TRAN_DATA.tran_debit_credit = 'D'
            AND (w_available_balance) < TRAN_DATA.tran_amount
         THEN
            IF    w_credit_limit < abs (w_available_balance)
               OR w_credit_limit = 0
            THEN
               w_status := 'E';
               w_errm :=
                     'Credit Limit ('
                  || w_available_balance
                  || ') Exceed For This Transaction!';
               RAISE EXCEPTION USING MESSAGE = w_errm;
            END IF;
         END IF;
      END IF;


      IF w_cash_gl_code = w_tran_gl_code
      THEN
         BEGIN
            SELECT teller_id
              INTO STRICT w_cash_user_id
              FROM finance_transaction_telbal
             WHERE teller_id = p_app_user_id;

            UPDATE finance_transaction_telbal
               SET total_credit_amount =
                      total_credit_amount + TRAN_DATA.credit_amount,
                   total_debit_amount =
                      total_debit_amount + TRAN_DATA.debit_amount,
                   cash_balance = cash_balance + TRAN_DATA.balance_amount,
                   last_balance_update = w_last_balance_update,
                   last_transaction_date = w_last_transaction_date,
                   is_balance_updated = FALSE
             WHERE teller_id = p_app_user_id;
         EXCEPTION
            WHEN NO_DATA_FOUND
            THEN
               INSERT INTO finance_transaction_telbal (branch_code,
                                                       teller_id,
                                                       cash_od_allowed,
                                                       is_balance_updated,
                                                       credit_limit_amount,
                                                       debit_limit_amount,
                                                       total_credit_amount,
                                                       total_debit_amount,
                                                       cash_balance,
                                                       last_balance_update,
                                                       last_transaction_date,
                                                       app_user_id,
                                                       app_data_time)
                    VALUES (p_branch_code,
                            p_app_user_id,
                            FALSE,
                            FALSE,
                            999999999999999.00,
                            999999999999999.00,
                            TRAN_DATA.credit_amount,
                            TRAN_DATA.debit_amount,
                            TRAN_DATA.balance_amount,
                            w_last_balance_update,
                            w_last_transaction_date,
                            p_app_user_id,
                            current_timestamp);
         END;
      END IF;

      INSERT INTO finance_transaction_details (branch_code,
                                               acbrn_code,
                                               transaction_date,
                                               batch_number,
                                               batch_serial,
                                               account_number,
                                               tran_gl_code,
                                               contra_gl_code,
                                               tran_debit_credit,
                                               tran_type,
                                               tran_amount,
                                               principal_amount,
                                               profit_amount,
                                               charge_amount,
                                               charge_code,
                                               cancel_amount,
                                               available_balance,
                                               tran_document_prefix,
                                               tran_document_number,
                                               tran_person_phone,
                                               tran_person_name,
                                               tran_sign_verified,
                                               system_posted_tran,
                                               transaction_narration,
                                               auth_by,
                                               auth_on,
                                               cancel_by,
                                               cancel_on,
                                               app_user_id,
                                               app_data_time)
           VALUES (p_branch_code,
                   TRAN_DATA.acbrn_code,
                   p_tran_date,
                   w_batch_number,
                   w_batch_serial,
                   w_account_number,
                   w_tran_gl_code,
                   TRAN_DATA.contra_gl_code,
                   TRAN_DATA.tran_debit_credit,
                   TRAN_DATA.tran_type,
                   TRAN_DATA.tran_amount,
                   TRAN_DATA.principal_amount,
                   TRAN_DATA.profit_amount,
                   TRAN_DATA.charge_amount,
                   TRAN_DATA.charge_code,
                   0,
                   w_available_balance,
                   TRAN_DATA.tran_document_prefix,
                   TRAN_DATA.tran_document_number,
                   TRAN_DATA.tran_person_phone,
                   TRAN_DATA.tran_person_name,
                   TRAN_DATA.tran_sign_verified,
                   TRAN_DATA.system_posted_tran,
                   TRAN_DATA.transaction_narration,
                   p_app_user_id,
                   current_timestamp,
                   NULL,
                   NULL,
                   p_app_user_id,
                   current_timestamp);
   /*
         IF w_account_number != '0'
         THEN
            SELECT w_status, w_errm
              INTO w_status, w_errm
              FROM fn_finance_acbal_hist (w_account_number,
                                          w_last_transaction_date);

            IF w_status = 'E'
            THEN
               RAISE EXCEPTION USING MESSAGE = w_errm;
            END IF;
         END IF;

         IF w_tran_gl_code != '0'
         THEN
            SELECT w_status, w_errm
              INTO w_status, w_errm
              FROM fn_finance_glbal_hist (w_tran_gl_code,
                                          p_branch_code,
                                          w_last_transaction_date);

            IF w_status = 'E'
            THEN
               RAISE EXCEPTION USING MESSAGE = w_errm;
            END IF;

            SELECT w_status, w_errm
              INTO w_status, w_errm
              FROM fn_finance_glmonbal_hist (w_tran_gl_code,
                                             p_branch_code,
                                             w_last_transaction_date);

            IF w_status = 'E'
            THEN
               RAISE EXCEPTION USING MESSAGE = w_errm;
            END IF;
         END IF;
         */
   END LOOP;

   IF w_total_debit_amount != w_total_credit_amount
   THEN
      w_status := 'E';
      w_errm :=
            'Total Debit ('
         || w_total_debit_amount
         || ') and Credit Amount ('
         || w_total_credit_amount
         || ') Must Be Same';
      RAISE EXCEPTION USING MESSAGE = w_errm;
   END IF;

   BEGIN
      INSERT INTO finance_transaction_master (branch_code,
                                              transaction_date,
                                              batch_number,
                                              tran_type,
                                              total_debit_amount,
                                              total_credit_amount,
                                              tran_source_table,
                                              tran_source_key,
                                              transaction_narration,
                                              system_posted_tran,
                                              auth_by,
                                              auth_on,
                                              cancel_by,
                                              cancel_on,
                                              app_user_id,
                                              app_data_time)
           VALUES (p_branch_code,
                   p_tran_date,
                   w_batch_number,
                   p_transaction_type,
                   w_total_debit_amount,
                   w_total_credit_amount,
                   p_tran_source,
                   'NA',
                   p_tran_narration,
                   w_system_posted_tran,
                   p_app_user_id,
                   current_timestamp,
                   NULL,
                   NULL,
                   p_app_user_id,
                   current_timestamp);
   END;

   BEGIN
      DELETE FROM finance_transaction_table S
            WHERE S.app_user_id = p_app_user_id;
   END;

   o_batch_number := w_batch_number;
   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
         o_batch_number := 0;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
         o_batch_number := 0;
      END IF;
END;
$$;

-- fn_finance_post_tran_cancel
CREATE OR REPLACE FUNCTION fn_finance_post_tran_cancel(p_branch_code integer, p_app_user_id character, p_tran_date date, p_batch_number integer, p_cancel_reason character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_error_message           VARCHAR;
   w_status                  VARCHAR;
   w_batch_number            INTEGER;
   w_check                   BOOLEAN;
   w_account_number          VARCHAR := '0';
   w_transaction_date        DATE;
   w_last_balance_update     DATE;
   w_last_transaction_date   DATE;
   w_last_monbal_update      DATE;
   TRAN_DATA                 RECORD;
   w_tran_gl_code            VARCHAR := '0';
   w_cash_gl_code            VARCHAR := '0';
   w_cash_transaction        BOOLEAN;
   w_total_leg               INTEGER;
   w_total_debit_amount      NUMERIC (22, 2) := 0;
   w_total_credit_amount     NUMERIC (22, 2) := 0;
   w_available_balance       NUMERIC (22, 2) := 0;
   w_batch_serial            INTEGER := 0;
   w_counter                 INTEGER := 0;
BEGIN
   BEGIN
      SELECT count (1)
       INTO w_counter
       FROM finance_transaction_details S
      WHERE     S.branch_code = p_branch_code
            AND s.transaction_date = p_tran_date
            AND s.batch_number = p_batch_number;
   END;

   IF w_counter = 0
   THEN
      RAISE EXCEPTION USING MESSAGE = 'Invalid Batch Information';
   END IF;

   w_counter := 0;

   BEGIN
      SELECT cash_gl_code
        INTO STRICT w_cash_gl_code
        FROM finance_application_settings;
   EXCEPTION
      WHEN NO_DATA_FOUND
      THEN
         RAISE EXCEPTION USING MESSAGE = 'Invalid Cash Ledger Code!';
   END;

   FOR TRAN_DATA
      IN (  SELECT branch_code,
                   transaction_date,
                   batch_serial,
                   account_number,
                   tran_gl_code,
                   contra_gl_code,
                   tran_debit_credit,
                   tran_type,
                   tran_amount,
                   (CASE
                       WHEN tran_debit_credit = 'C' THEN -tran_amount
                       ELSE tran_amount
                    END) balance_amount,
                   (CASE
                       WHEN tran_debit_credit = 'D' THEN -tran_amount
                       ELSE 0
                    END) debit_amount,
                   (CASE
                       WHEN tran_debit_credit = 'C' THEN -tran_amount
                       ELSE 0
                    END) credit_amount,
                   available_balance,
                   tran_document_prefix,
                   tran_document_number,
                   tran_person_phone,
                   tran_person_name,
                   tran_sign_verified,
                   system_posted_tran,
                   transaction_narration,
                   app_user_id,
                   app_data_time
              FROM finance_transaction_details S
             WHERE     S.branch_code = p_branch_code
                   AND s.transaction_date = p_tran_date
                   AND s.batch_number = p_batch_number
                   AND s.cancel_by IS NULL
          ORDER BY batch_serial)
   LOOP
      w_account_number := TRAN_DATA.account_number;
      w_transaction_date := TRAN_DATA.transaction_date;
      w_tran_gl_code := TRAN_DATA.tran_gl_code;
      w_total_debit_amount := w_total_debit_amount + TRAN_DATA.debit_amount;
      w_total_credit_amount :=
         w_total_credit_amount + TRAN_DATA.credit_amount;
      w_batch_serial := w_batch_serial + 1;
      w_counter := w_counter + 1;

      IF w_tran_gl_code != '0'
      THEN
         BEGIN
            SELECT gl_balance,
                   COALESCE (last_balance_update, w_transaction_date)
                      last_balance_update,
                   COALESCE (last_transaction_date, w_transaction_date)
                      last_transaction_date,
                   COALESCE (last_monbal_update, w_transaction_date)
                      last_monbal_update
              INTO STRICT w_available_balance,
                          w_last_balance_update,
                          w_last_transaction_date,
                          w_last_monbal_update
              FROM finance_ledger_balance
             WHERE     branch_code = TRAN_DATA.branch_code
                   AND gl_code = w_tran_gl_code;

            w_last_balance_update :=
               LEAST (w_last_balance_update, w_transaction_date);
            w_last_transaction_date :=
               GREATEST (w_last_transaction_date, w_transaction_date);
            w_last_monbal_update :=
               LEAST (w_last_monbal_update, w_transaction_date);

            UPDATE finance_ledger_balance
               SET gl_balance = gl_balance + TRAN_DATA.balance_amount,
                   total_debit_sum = total_debit_sum + TRAN_DATA.debit_amount,
                   total_credit_sum =
                      total_credit_sum + TRAN_DATA.credit_amount,
                   last_balance_update = w_last_balance_update,
                   last_transaction_date = w_last_transaction_date,
                   last_monbal_update = w_last_monbal_update,
                   is_balance_updated = FALSE,
                   is_monbal_updated = FALSE,
                   is_monbal_recpay_updated = FALSE
             WHERE     branch_code = TRAN_DATA.branch_code
                   AND gl_code = w_tran_gl_code;

            UPDATE finance_cash_and_bank_ledger
               SET last_balance_update = w_last_balance_update,
                   last_transaction_date = w_last_transaction_date,
                   is_balance_updated = FALSE
             WHERE     branch_code = TRAN_DATA.branch_code
                   AND gl_code = w_tran_gl_code;

            DELETE FROM
               finance_ledger_balance_hist
                  WHERE     gl_code = w_tran_gl_code
                        AND transaction_date = w_transaction_date
                        AND branch_code = TRAN_DATA.branch_code;

            DELETE FROM
               finance_led_rec_pay_bal_hist
                  WHERE     gl_code = TRAN_DATA.contra_gl_code
                        AND transaction_date = w_transaction_date
                        AND branch_code = TRAN_DATA.branch_code;

            IF w_cash_gl_code = w_tran_gl_code
            THEN
               BEGIN
                  UPDATE finance_transaction_telbal
                     SET total_credit_amount =
                            total_credit_amount + TRAN_DATA.credit_amount,
                         total_debit_amount =
                            total_debit_amount + TRAN_DATA.debit_amount,
                         cash_balance =
                            cash_balance + TRAN_DATA.balance_amount
                   WHERE teller_id = TRAN_DATA.app_user_id;
               END;
            END IF;
         END;
      END IF;

      IF w_account_number != '0'
      THEN
         BEGIN
            SELECT COALESCE (account_balance, 0),
                   COALESCE (last_balance_update, w_transaction_date)
                      last_balance_update,
                   COALESCE (last_transaction_date, w_transaction_date)
                      last_transaction_date,
                   COALESCE (last_monbal_update, w_transaction_date)
                      last_monbal_update
              INTO STRICT w_available_balance,
                          w_last_balance_update,
                          w_last_transaction_date,
                          w_last_monbal_update
              FROM finance_accounts_balance
             WHERE account_number = w_account_number;
         EXCEPTION
            WHEN NO_DATA_FOUND
            THEN
               RAISE EXCEPTION
               USING MESSAGE = 'Invalid Account Number !' || w_account_number;
         END;

         w_last_transaction_date :=
            GREATEST (w_last_transaction_date, w_transaction_date);
         w_last_balance_update :=
            least (w_last_balance_update, w_transaction_date);
         w_last_monbal_update :=
            LEAST (w_last_monbal_update, w_transaction_date);

         UPDATE finance_accounts_balance
            SET account_balance = account_balance + TRAN_DATA.balance_amount,
                total_debit_amount =
                   total_debit_amount + TRAN_DATA.debit_amount,
                total_credit_amount =
                   total_credit_amount + TRAN_DATA.credit_amount,
                last_balance_update = w_last_balance_update,
                last_transaction_date = w_last_transaction_date,
                last_monbal_update = w_last_monbal_update,
                is_balance_updated = FALSE
          WHERE account_number = w_account_number;

         DELETE FROM
            finance_accounts_balance_hist
               WHERE     account_number = w_account_number
                     AND transaction_date = w_transaction_date;
      END IF;

      BEGIN
         UPDATE finance_transaction_details S
            SET cancel_amount = tran_amount,
                cancel_by = p_app_user_id,
                cancel_on = current_timestamp,
                cancel_remarks = p_cancel_reason
          WHERE     S.branch_code = p_branch_code
                AND s.transaction_date = p_tran_date
                AND s.batch_number = p_batch_number;

         UPDATE finance_transaction_master M
            SET cancel_by = p_app_user_id,
                cancel_on = current_timestamp,
                cancel_remarks = p_cancel_reason
          WHERE     M.branch_code = p_branch_code
                AND M.transaction_date = p_tran_date
                AND M.batch_number = p_batch_number;

         UPDATE finance_cash_transaction M
            SET cancel_by = p_app_user_id,
                cancel_on = current_timestamp,
                cancel_remarks = p_cancel_reason
          WHERE     M.branch_code = p_branch_code
                AND M.transaction_date = p_tran_date
                AND M.batch_number = p_batch_number;
      END;
   END LOOP;

   IF w_counter = 0
   THEN
      RAISE EXCEPTION USING MESSAGE = 'Batch Already Canceled!';
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_error_message;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_query_account_statement
CREATE OR REPLACE FUNCTION fn_finance_query_account_statement(p_account_number character, p_from_date date, p_upto_date date, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                  VARCHAR;
   w_counter                 INTEGER;
   w_errm                    VARCHAR;
   w_last_transaction_date   DATE;
   w_account_number          VARCHAR;
   w_account_title           VARCHAR;
   w_account_balance         NUMERIC (22, 2) := 0;
BEGIN
   SELECT count (account_number)
     INTO w_counter
     FROM finance_accounts_balance
    WHERE account_number = p_account_number;

   IF w_counter = 0
   THEN
      RAISE EXCEPTION USING MESSAGE = 'Invalid Account Number!';
   END IF;

   SELECT account_number,
          account_title,
          account_balance,
          last_transaction_date
     INTO w_account_number,
          w_account_title,
          w_account_balance,
          w_last_transaction_date
     FROM finance_accounts_balance
    WHERE account_number = p_account_number;

   SELECT w_status, w_errm
     INTO w_status, w_errm
     FROM fn_finance_acbal_hist (p_account_number, w_last_transaction_date);

   DELETE FROM appauth_query_table
         WHERE app_user_id = p_app_user_id;

   INSERT INTO appauth_query_table (chr_column1,
                                    chr_column3,
                                    chr_column4,
                                    dec_column4,
                                    dat_column1,
                                    chr_column2,
                                    dec_column1,
                                    dec_column2,
                                    dec_column3,
                                    app_user_id)
      SELECT serial_number,
             w_account_number,
             w_account_title,
             w_account_balance,
             transaction_date,
             transaction_narration,
             credit_balance,
             debit_balance,
             SUM (credit_balance - debit_balance)
                OVER (ORDER BY serial_number) account_balance,
             p_app_user_id
        FROM (SELECT 1  serial_number,
                     p_from_date - 1 transaction_date,
                     'Opening Balance' transaction_narration,
                     (CASE
                         WHEN o_account_balance > 0 THEN o_account_balance
                         ELSE 0
                      END) credit_balance,
                     (CASE
                         WHEN o_account_balance < 0
                         THEN
                            abs (o_account_balance)
                         ELSE
                            0
                      END) debit_balance
                FROM fn_finance_get_ason_acbal (p_account_number,
                                                p_from_date - 1)
              UNION ALL
              SELECT   (ROW_NUMBER ()
                        OVER (
                           ORDER BY
                              transaction_date, batch_number, batch_serial))
                     + 1 serial_number,
                     transaction_date,
                     transaction_narration,
                     (CASE
                         WHEN tran_debit_credit = 'C' THEN tran_amount
                         ELSE 0
                      END) credit_balance,
                     (CASE
                         WHEN tran_debit_credit = 'D' THEN tran_amount
                         ELSE 0
                      END) debit_balance
                FROM finance_transaction_details
               WHERE     account_number = p_account_number
                     AND cancel_by IS NULL
                     AND transaction_date BETWEEN p_from_date AND p_upto_date)
             a;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_query_daily_transaction
CREATE OR REPLACE FUNCTION fn_finance_query_daily_transaction(p_branch_code integer, p_from_date date, p_upto_date date, p_account_number character, p_tran_gl_code character, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_errm        VARCHAR;
   w_status      VARCHAR;
   w_sql_stat    TEXT := '';
   w_ason_date   DATE;
   w_from_date   DATE;
   w_upto_date   DATE;
BEGIN
   IF p_from_date = p_upto_date
   THEN
      w_ason_date := p_from_date;
   ELSE
      w_from_date := p_from_date;
      w_upto_date := p_upto_date;
   END IF;

   DELETE FROM appauth_query_table
         WHERE app_user_id = p_app_user_id;

   IF p_account_number <> '0'
   THEN
      w_sql_stat :=
            'INSERT INTO appauth_query_table (int_column1,
                                  dat_column1,
                                  int_column2,
                                  chr_column1,
                                  chr_column2,
                                  chr_column3,
                                  chr_column4,
                                  chr_column5,
                                  dec_column1,
                                  dec_column2,
                                  chr_column6,
                                  chr_column7,
                                  chr_column8,
                                  dat_column2,
                                  chr_column9,
                                  dat_column3,
                                  app_user_id)
      SELECT t.branch_code,
             t.transaction_date,
             t.batch_number,
             t.tran_gl_code,
             l.gl_name,
             t.account_number,
             a.account_title account_name,
             (case when t.tran_debit_credit=''C'' then ''Payment'' else ''Receipt'' end) tran_debit_credit,
             t.tran_amount,
             t.cancel_amount,
             t.tran_document_number,
             t.transaction_narration,
             t.cancel_by,
             t.cancel_on,
             t.app_user_id,
             t.app_data_time,
             '''
         || p_app_user_id
         || '''
        FROM finance_transaction_details t, finance_general_ledger l, finance_accounts_balance a
       WHERE t.tran_gl_code = l.gl_code 
       and a.account_number=t.account_number
       and a.account_number= '''
         || p_account_number
         || '''';
   ELSIF p_tran_gl_code <> '0'
   THEN
      w_sql_stat :=
            'INSERT INTO appauth_query_table (int_column1,
                                  dat_column1,
                                  int_column2,
                                  chr_column1,
                                  chr_column2,
                                  chr_column3,
                                  chr_column4,
                                  chr_column5,
                                  dec_column1,
                                  dec_column2,
                                  chr_column6,
                                  chr_column7,
                                  chr_column8,
                                  dat_column2,
                                  chr_column9,
                                  dat_column3,
                                  app_user_id)
      SELECT t.branch_code,
             t.transaction_date,
             t.batch_number,
             t.tran_gl_code,
             l.gl_name,
             t.account_number,
             '' '' account_name,
             (case when t.tran_debit_credit=''C'' then ''Payment'' else ''Receipt'' end) tran_debit_credit,
             t.tran_amount,
             t.cancel_amount,
             t.tran_document_number,
             t.transaction_narration,
             t.cancel_by,
             t.cancel_on,
             t.app_user_id,
             t.app_data_time,
             '''
         || p_app_user_id
         || '''
        FROM finance_transaction_details t, finance_general_ledger l
       WHERE t.tran_gl_code = l.gl_code ';
   END IF;

   IF p_account_number <> '0' OR p_tran_gl_code <> '0'
   THEN
      IF p_tran_gl_code <> '0'
      THEN
         w_sql_stat :=
               w_sql_stat
            || ' and t.tran_gl_code = '''
            || p_tran_gl_code
            || '''';
      END IF;

      IF w_from_date IS NOT NULL AND w_upto_date IS NOT NULL
      THEN
         w_sql_stat :=
               w_sql_stat
            || ' and t.transaction_date between '''
            || w_from_date
            || ''' and '''
            || w_upto_date
            || '''';
      END IF;

      IF w_ason_date IS NOT NULL
      THEN
         w_sql_stat :=
               w_sql_stat
            || ' and t.transaction_date = '''
            || w_ason_date
            || '''';
      END IF;

      IF p_branch_code IS NOT NULL
      THEN
         w_sql_stat := w_sql_stat || ' and t.branch_code = ' || p_branch_code;
      END IF;


      --RAISE EXCEPTION USING MESSAGE = w_sql_stat;

      EXECUTE w_sql_stat;
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_query_ledger_statement
CREATE OR REPLACE FUNCTION fn_finance_query_ledger_statement(p_gl_code character, p_branch_code integer, p_from_date date, p_upto_date date, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                 VARCHAR;
   w_counter                INTEGER;
   w_errm                   VARCHAR;
   w_gl_name                VARCHAR;
   w_current_business_day   DATE;
   w_gl_balance             NUMERIC (20, 2);
BEGIN
   SELECT count (gl_code)
     INTO w_counter
     FROM finance_general_ledger
    WHERE gl_code = p_gl_code;

   DELETE FROM appauth_query_table
         WHERE app_user_id = p_app_user_id;

   IF w_counter = 0
   THEN
      RAISE EXCEPTION USING MESSAGE = 'Invalid Ledger Code!';
   END IF;

   --    RAISE EXCEPTION USING MESSAGE = p_branch_code;

   SELECT gl_name
     INTO w_gl_name
     FROM finance_general_ledger
    WHERE gl_code = p_gl_code;

   IF p_branch_code = 0
   THEN
      INSERT INTO appauth_query_table (chr_column1,
                                       dat_column1,
                                       chr_column2,
                                       dec_column1,
                                       dec_column2,
                                       dec_column3,
                                       app_user_id)
           SELECT serial_number,
                  transaction_date,
                  transaction_narration,
                  credit_balance,
                  debit_balance,
                  SUM (credit_balance - debit_balance)
                     OVER (ORDER BY serial_number) ledger_balance,
                  p_app_user_id
             FROM (SELECT 1  serial_number,
                          p_from_date - 1 transaction_date,
                          'Opening Balance' transaction_narration,
                          (CASE
                              WHEN o_gl_balance > 0 THEN o_gl_balance
                              ELSE 0
                           END) credit_balance,
                          (CASE
                              WHEN o_gl_balance < 0 THEN abs (o_gl_balance)
                              ELSE 0
                           END) debit_balance
                     FROM fn_finance_get_ason_glbal (p_branch_code,
                                                     p_gl_code,
                                                     p_from_date - 1)
                   UNION ALL
                   SELECT   (ROW_NUMBER ()
                             OVER (
                                ORDER BY
                                   transaction_date, batch_number, batch_serial))
                          + 1 serial_number,
                          transaction_date,
                          transaction_narration,
                          (CASE
                              WHEN tran_debit_credit = 'C' THEN tran_amount
                              ELSE 0
                           END) credit_balance,
                          (CASE
                              WHEN tran_debit_credit = 'D' THEN tran_amount
                              ELSE 0
                           END) debit_balance
                     FROM finance_transaction_details
                    WHERE     tran_gl_code = p_gl_code
                          AND transaction_date BETWEEN p_from_date
                                                   AND p_upto_date) a
         ORDER BY serial_number;

      SELECT sum (gl_balance)
        INTO w_gl_balance
        FROM finance_ledger_balance
       WHERE gl_code = p_gl_code;

      UPDATE appauth_query_table
         SET chr_column3 = w_gl_name, dec_column4 = w_gl_balance
       WHERE app_user_id = p_app_user_id;
   ELSIF p_branch_code > 0
   THEN
      INSERT INTO appauth_query_table (chr_column1,
                                       dat_column1,
                                       chr_column2,
                                       dec_column1,
                                       dec_column2,
                                       dec_column3,
                                       app_user_id)
           SELECT serial_number,
                  transaction_date,
                  transaction_narration,
                  credit_balance,
                  debit_balance,
                  SUM (credit_balance - debit_balance)
                     OVER (ORDER BY serial_number) ledger_balance,
                  p_app_user_id
             FROM (SELECT 1  serial_number,
                          p_from_date - 1 transaction_date,
                          'Opening Balance' transaction_narration,
                          (CASE
                              WHEN o_gl_balance > 0 THEN o_gl_balance
                              ELSE 0
                           END) credit_balance,
                          (CASE
                              WHEN o_gl_balance < 0 THEN abs (o_gl_balance)
                              ELSE 0
                           END) debit_balance
                     FROM fn_finance_get_ason_glbal (p_branch_code,
                                                     p_gl_code,
                                                     p_from_date - 1)
                   UNION ALL
                   SELECT   (ROW_NUMBER ()
                             OVER (
                                ORDER BY
                                   transaction_date, batch_number, batch_serial))
                          + 1 serial_number,
                          transaction_date,
                          transaction_narration,
                          (CASE
                              WHEN tran_debit_credit = 'C' THEN tran_amount
                              ELSE 0
                           END) credit_balance,
                          (CASE
                              WHEN tran_debit_credit = 'D' THEN tran_amount
                              ELSE 0
                           END) debit_balance
                     FROM finance_transaction_details
                    WHERE     tran_gl_code = p_gl_code
                          AND acbrn_code = p_branch_code
                          AND cancel_by IS NULL
                          AND transaction_date BETWEEN p_from_date
                                                   AND p_upto_date) a
         ORDER BY serial_number;

      SELECT sum (gl_balance)
        INTO w_gl_balance
        FROM finance_ledger_balance
       WHERE branch_code = p_branch_code AND gl_code = p_gl_code;

      UPDATE appauth_query_table
         SET chr_column3 = w_gl_name, dec_column4 = w_gl_balance
       WHERE app_user_id = p_app_user_id;
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_finance_telbal_hist
CREATE OR REPLACE FUNCTION fn_finance_telbal_hist(p_teller_id character, p_branch_code integer, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_teller_list      RECORD;
   rec_date_list        RECORD;
   w_calculate_date     DATE;
   w_teller_banalce     NUMERIC (22, 2) := 0;
   w_cum_credit_sum     NUMERIC (22, 2) := 0;
   w_cum_debit_sum      NUMERIC (22, 2) := 0;
   w_total_debit_sum    NUMERIC (22, 2) := 0;
   w_total_credit_sum   NUMERIC (22, 2) := 0;
   w_status             VARCHAR;
   w_errm               VARCHAR;
   w_tran_gl_code       VARCHAR;
BEGIN
   BEGIN
      SELECT cash_gl_code
        INTO w_tran_gl_code
        FROM finance_application_settings;
   END;

   FOR rec_teller_list
      IN (SELECT branch_code,
                 teller_id,
                 last_transaction_date,
                 last_balance_update
            FROM finance_transaction_telbal
           WHERE     branch_code = p_branch_code
                 AND teller_id = p_teller_id
                 AND NOT is_balance_updated)
   LOOP
      w_calculate_date := rec_teller_list.last_balance_update;

      SELECT COALESCE (teller_balance, 0.00),
             COALESCE (cum_credit_sum, 0.00),
             COALESCE (cum_debit_sum, 0.00)
        INTO w_teller_banalce, w_cum_credit_sum, w_cum_debit_sum
        FROM finance_tran_telbal_hist h
       WHERE     h.teller_id = rec_teller_list.teller_id
             AND branch_code = rec_teller_list.branch_code
             AND h.transaction_date =
                 (SELECT max (transaction_date)
                   FROM finance_tran_telbal_hist
                  WHERE     teller_id = rec_teller_list.teller_id
                        AND transaction_date <= w_calculate_date - 1);

      w_teller_banalce := COALESCE (w_teller_banalce, 0.00);
      w_cum_credit_sum := COALESCE (w_cum_credit_sum, 0.00);
      w_cum_debit_sum := COALESCE (w_cum_debit_sum, 0.00);

      FOR rec_date_list
         IN (  SELECT transaction_date,
                      COALESCE (SUM (debit_amount), 0.00) total_debit_amount,
                      COALESCE (sum (credit_amount), 0.00) total_credit_amount
                 FROM (  SELECT transaction_date,
                                sum (cash_credit_amount) credit_amount,
                                sum (cash_debit_amount) debit_amount
                           FROM (SELECT transaction_date,
                                        (CASE
                                            WHEN tran_debit_credit = 'D'
                                            THEN
                                               tran_amount
                                            ELSE
                                               0
                                         END) cash_credit_amount,
                                        (CASE
                                            WHEN tran_debit_credit = 'C'
                                            THEN
                                               tran_amount
                                            ELSE
                                               0
                                         END) cash_debit_amount
                                   FROM finance_transaction_details t
                                  WHERE     tran_gl_code = w_tran_gl_code
                                        AND app_user_id = p_teller_id
                                        AND transaction_date >
                                              rec_teller_list.last_balance_update
                                            - 1
                                        AND cancel_by IS NULL) t
                       GROUP BY transaction_date
                       UNION ALL
                         SELECT transaction_date,
                                sum (cash_credit_amount) cash_payment_amount,
                                sum (cash_debit_amount) cash_receive_amount
                           FROM (SELECT org_teller_id,
                                        transaction_date,
                                        (CASE
                                            WHEN tran_debit_credit = 'C'
                                            THEN
                                               tran_amount
                                            ELSE
                                               0
                                         END) cash_credit_amount,
                                        (CASE
                                            WHEN tran_debit_credit = 'D'
                                            THEN
                                               tran_amount
                                            ELSE
                                               0
                                         END) cash_debit_amount
                                   FROM finance_tran_telbal_details t
                                  WHERE     org_teller_id = p_teller_id
                                        AND transaction_date >
                                              rec_teller_list.last_balance_update
                                            - 1
                                        AND auth_by IS NOT NULL) t
                       GROUP BY transaction_date) T
             GROUP BY transaction_date
             ORDER BY transaction_date)
      LOOP
         w_calculate_date := rec_date_list.transaction_date;
         w_total_credit_sum := rec_date_list.total_credit_amount;
         w_total_debit_sum := rec_date_list.total_debit_amount;
         w_cum_credit_sum :=
            w_cum_credit_sum + rec_date_list.total_credit_amount;
         w_cum_debit_sum :=
            w_cum_debit_sum + rec_date_list.total_debit_amount;
         w_teller_banalce :=
            w_teller_banalce + (w_total_credit_sum - w_total_debit_sum);

         DELETE FROM
            finance_tran_telbal_hist
               WHERE     branch_code = rec_teller_list.branch_code
                     AND teller_id = p_teller_id
                     AND transaction_date = w_calculate_date;

         INSERT INTO finance_tran_telbal_hist (branch_code,
                                               transaction_date,
                                               teller_id,
                                               total_debit_sum,
                                               total_credit_sum,
                                               cum_debit_sum,
                                               cum_credit_sum,
                                               teller_balance,
                                               app_user_id,
                                               app_data_time)
              VALUES (rec_teller_list.branch_code,
                      w_calculate_date,
                      p_teller_id,
                      COALESCE (w_total_debit_sum, 0.00),
                      COALESCE (w_total_credit_sum, 0.00),
                      COALESCE (w_cum_credit_sum, 0.00),
                      COALESCE (w_cum_debit_sum, 0.00),
                      COALESCE (w_teller_banalce, 0.00),
                      'SYSTEM',
                      current_timestamp);
      END LOOP;

      UPDATE finance_transaction_telbal
         SET last_balance_update = w_calculate_date,
             is_balance_updated = TRUE
       WHERE     branch_code = rec_teller_list.branch_code
             AND teller_id = p_teller_id;
   END LOOP;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_get_inventory_number
CREATE OR REPLACE FUNCTION fn_get_inventory_number(p_inv_code integer, p_branch_code integer, p_inv_prefix character, p_inv_naration character, p_length integer DEFAULT 1) RETURNS character varying
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_message              VARCHAR;
   w_last_used_number     INTEGER;
   w_return               VARCHAR;
   w_inv_prefix           VARCHAR;
   w_number_with_prefix   VARCHAR;
   w_inv_length           INTEGER;
BEGIN
   BEGIN
      SELECT last_used_number, inv_prefix, inv_length
        INTO w_last_used_number, w_inv_prefix, w_inv_length
        FROM appauth_inventory_number s
       WHERE s.inv_code = p_inv_code AND s.branch_code = p_branch_code;

      IF NOT FOUND
      THEN
         INSERT INTO appauth_inventory_number (inv_code,
                                               branch_code,
                                               app_user_id,
                                               inv_prefix,
                                               last_used_number,
                                               inv_naration,
                                               inv_length)
              VALUES (p_inv_code,
                      p_branch_code,
                      NULL,
                      P_inv_prefix,
                      1,
                      p_inv_naration,
                      p_length);

         w_last_used_number := 1;
         w_inv_prefix := P_inv_prefix;
         w_inv_length := p_length;
      END IF;
   EXCEPTION
      WHEN NO_DATA_FOUND
      THEN
         INSERT INTO appauth_inventory_number (inv_code,
                                               branch_code,
                                               app_user_id,
                                               inv_prefix,
                                               last_used_number,
                                               inv_naration,
                                               inv_length)
              VALUES (p_inv_code,
                      p_branch_code,
                      NULL,
                      P_inv_prefix,
                      0,
                      p_inv_naration,
                      p_length);

         w_last_used_number := 1;
         w_inv_prefix := P_inv_prefix;
         w_inv_length := p_length;
   END;

   -- limit 100 for update;

   UPDATE appauth_inventory_number s
      SET last_used_number = last_used_number + 1
    WHERE s.inv_code = p_inv_code AND s.branch_code = p_branch_code;

   IF w_inv_length > 1
   THEN
      w_number_with_prefix :=
            w_inv_prefix
         || lpad (cast (w_last_used_number AS VARCHAR), w_inv_length, '0');
      w_return := w_number_with_prefix;
   ELSE
      w_return := w_inv_prefix || w_last_used_number;
   END IF;

   RETURN w_return;
END;
$$;

-- fn_run_finance_all_report
CREATE OR REPLACE FUNCTION fn_run_finance_all_report(p_app_user_id character, p_report_name character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_account_list         RECORD;
   rec_date_list            RECORD;
   w_current_business_day   DATE;
   w_opening_date           DATE;
   w_ason_date              DATE;
   w_from_date              DATE;
   w_upto_date              DATE;
   w_sql_stat               TEXT := '';
   w_account_type           VARCHAR;
   w_zero_balance           VARCHAR;
   w_delar_id               INTEGER;
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_closing_balance        NUMERIC (22, 2);
   w_opening_balance        NUMERIC (22, 2);
   w_branch_code            INTEGER;
   w_gl_name                VARCHAR;
   w_cash_gl_code           VARCHAR;
   w_account_number         VARCHAR;
   w_employee_id            VARCHAR;
   rec_branch_list          RECORD;
   w_teller_id              NUMERIC (22, 2);
BEGIN
   SELECT CASE
             WHEN parameter_values != ''
             THEN
                cast (parameter_values AS INTEGER)
          END w_branch_code
     INTO w_branch_code
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_branch_code'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   SELECT CASE
             WHEN parameter_values != '' THEN cast (parameter_values AS DATE)
          END p_from_date
     INTO w_from_date
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_from_date'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   SELECT CASE
             WHEN parameter_values != '' THEN cast (parameter_values AS DATE)
          END p_upto_date
     INTO w_upto_date
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_upto_date'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   SELECT CASE
             WHEN parameter_values != '' THEN cast (parameter_values AS DATE)
          END p_ason_date
     INTO w_ason_date
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_ason_date'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   IF w_from_date = w_upto_date AND w_ason_date IS NULL
   THEN
      w_ason_date := w_upto_date;
   END IF;


   IF p_report_name = 'finance_account_balance_report'
   THEN
      SELECT CASE WHEN parameter_values != '' THEN parameter_values END
       INTO w_account_type
       FROM appauth_report_parameter
      WHERE     parameter_name = 'p_account_type'
            AND report_name = p_report_name
            AND app_user_id = p_app_user_id;

      SELECT CASE WHEN parameter_values != '' THEN parameter_values END
       INTO w_zero_balance
       FROM appauth_report_parameter
      WHERE     parameter_name = 'p_zero_balance'
            AND report_name = p_report_name
            AND app_user_id = p_app_user_id;

      SELECT CASE WHEN parameter_values != '' THEN parameter_values END
       INTO w_account_number
       FROM appauth_report_parameter
      WHERE     parameter_name = 'p_account_number'
            AND report_name = p_report_name
            AND app_user_id = p_app_user_id;

      SELECT CASE WHEN parameter_values != '' THEN parameter_values END
       INTO w_employee_id
       FROM appauth_report_parameter
      WHERE     parameter_name = 'p_employee_id'
            AND report_name = p_report_name
            AND app_user_id = p_app_user_id;

      BEGIN
         SELECT *
           INTO w_status, w_errm
           FROM fn_finance_balance_histac (w_branch_code, w_account_number);
      END;


      w_sql_stat :=
         'INSERT INTO appauth_report_table_tabular (report_column1,
                                          report_column2,
                                          report_column3,
                                          report_column4,
                                          report_column5,
                                          report_column6,
                                          report_column7,
                                          report_column8,
                                          report_column9,
                                          app_user_id)
SELECT h.account_number,
       b.branch_code,
       '''' center_code,
       b.client_id,
       b.account_type,
       b.account_title,
       h.cum_debit_sum,
       h.cum_credit_sum,
       h.account_balance,
       ''' || p_app_user_id || ''' 
  FROM finance_accounts_balance_hist h,
       (  SELECT b.account_number,
                 a.branch_code,
                 a.client_id,
                 a.account_type,
                 a.account_title,
                 max (transaction_date) transaction_date
            FROM finance_accounts_balance_hist b, finance_accounts_balance a
           WHERE b.account_number = a.account_number 
           and transaction_date<=''' || w_ason_date || ''' ';

      IF w_account_type IS NOT NULL
      THEN
         w_sql_stat :=
               w_sql_stat
            || ' and a.account_type = '''
            || w_account_type
            || '''';
      END IF;

      IF w_branch_code IS NOT NULL
      THEN
         w_sql_stat :=
            w_sql_stat || ' and a.branch_code = ' || w_branch_code || '';
      END IF;

      IF w_account_number IS NOT NULL
      THEN
         w_sql_stat :=
               w_sql_stat
            || ' and a.account_number = '''
            || w_account_number
            || '''';
      END IF;

      w_sql_stat := w_sql_stat || '     
        GROUP BY b.account_number,
                 a.branch_code,
                 a.client_id,
                 a.account_type,
                 a.account_title) b
 WHERE     h.account_number = b.account_number
       AND h.transaction_date = b.transaction_date ';

      IF w_zero_balance = 'N'
      THEN
         w_sql_stat := w_sql_stat || ' and h.account_balance <>0 ';
      END IF;

      -- client ids are text (C000001 customers, S1 suppliers): sort as text, shorter first
      w_sql_stat := w_sql_stat || ' order by length(b.client_id), b.client_id ';

      --RAISE EXCEPTION USING MESSAGE = w_sql_stat;
      EXECUTE w_sql_stat;
   ELSIF p_report_name = 'finance_teller_balance_report'
   THEN
      SELECT CASE WHEN parameter_values != '' THEN parameter_values END
       INTO w_teller_id
       FROM appauth_report_parameter
      WHERE     parameter_name = 'p_teller_id'
            AND report_name = p_report_name
            AND app_user_id = p_app_user_id;


      FOR rec_branch_list
         IN (SELECT branch_code, teller_id FROM finance_transaction_telbal)
      LOOP
         SELECT *
         INTO w_status, w_errm
         FROM fn_finance_telbal_hist (rec_branch_list.teller_id,
                                      rec_branch_list.branch_code);
      END LOOP;

      w_sql_stat :=
         'INSERT INTO appauth_report_table_tabular (report_column1,
                                          report_column2,
                                          report_column3,
                                          report_column4,
                                          report_column5,
                                          report_column6,
                                          app_user_id)
   WITH
      opening_balance
      AS
         (SELECT h.teller_id,
                 COALESCE (teller_balance, 0.00) teller_balance,
                 COALESCE (cum_credit_sum, 0.00) cum_credit_sum,
                 COALESCE (cum_debit_sum, 0.00) cum_debit_sum
            FROM finance_tran_telbal_hist h
           WHERE     branch_code = ' || w_branch_code || ' ';

      IF w_teller_id IS NOT NULL
      THEN
         w_sql_stat :=
            w_sql_stat || ' AND h.teller_id =  ''' || w_teller_id || '''';
      END IF;

      w_sql_stat := w_sql_stat || ' AND h.transaction_date =
                     (SELECT max (transaction_date)
                       FROM finance_tran_telbal_hist
                      WHERE     branch_code = ' || w_branch_code || ' ';

      IF w_teller_id IS NOT NULL
      THEN
         w_sql_stat :=
            w_sql_stat || ' AND h.teller_id =  ''' || w_teller_id || '''';
      END IF;

      w_sql_stat :=
            w_sql_stat
         || ' AND transaction_date < '''
         || w_from_date
         || ''')),
      periodic_balance
      AS
         (  SELECT b.teller_id,
                   sum (b.total_debit_sum) this_period_debit_sum,
                   sum (b.total_credit_sum) this_period_credit_sum
              FROM finance_tran_telbal_hist b
             WHERE     b.branch_code = '
         || w_branch_code
         || '';

      IF w_teller_id IS NOT NULL
      THEN
         w_sql_stat :=
            w_sql_stat || ' AND h.teller_id =  ''' || w_teller_id || '''';
      END IF;

      w_sql_stat :=
            w_sql_stat
         || ' 
                   AND b.transaction_date BETWEEN '''
         || w_from_date
         || ''' 
                                              AND '''
         || w_upto_date
         || ''' 
          GROUP BY b.teller_id),
      teller_balance
      AS
         (SELECT COALESCE (o.teller_id, p.teller_id) teller_id,
                 teller_balance opening_balance,
                 COALESCE (this_period_debit_sum, 0.00) this_period_debit_sum,
                 COALESCE (this_period_credit_sum, 0.00) this_period_credit_sum,
                   teller_balance
                 - (COALESCE (this_period_credit_sum, 0.00) - COALESCE (this_period_debit_sum, 0.00)) closing_balance
            FROM opening_balance o
                 FULL OUTER JOIN periodic_balance p
                    ON (o.teller_id = p.teller_id))
   SELECT teller_id,
          employee_name,
          opening_balance,
          this_period_debit_sum,
          this_period_credit_sum,
          closing_balance,
          '''
         || p_app_user_id
         || ''' 
     FROM teller_balance b, appauth_user_settings a
    WHERE b.teller_id = a.app_user_id';

      -- RAISE EXCEPTION USING MESSAGE = w_sql_stat;
      EXECUTE w_sql_stat;
   ELSIF p_report_name IN
            ('finance_cash_transaction_details', 'finance_ledger_statements')
   THEN
      BEGIN
         -- RAISE EXCEPTION USING MESSAGE = p_report_name;

         IF p_report_name = 'finance_cash_transaction_details'
         THEN
            SELECT cash_gl_code
              INTO w_cash_gl_code
              FROM appauth_user_settings
             WHERE app_user_id = p_app_user_id;
         ELSE
            SELECT CASE WHEN parameter_values != '' THEN parameter_values END p_gl_code
              INTO w_cash_gl_code
              FROM appauth_report_parameter
             WHERE     parameter_name = 'p_gl_code'
                   AND report_name = p_report_name
                   AND app_user_id = p_app_user_id;

            SELECT gl_name
              INTO w_gl_name
              FROM finance_general_ledger
             WHERE gl_code = w_cash_gl_code;

            INSERT INTO appauth_report_parameter (parameter_name,
                                                  report_name,
                                                  app_user_id,
                                                  parameter_values)
                 VALUES ('p_gl_name',
                         p_report_name,
                         p_app_user_id,
                         w_gl_name);
         END IF;

         FOR rec_branch_list
            IN (SELECT DISTINCT branch_code
                  FROM finance_ledger_balance
                 WHERE     last_transaction_date <> last_balance_update
                       AND gl_code = w_cash_gl_code
                       AND branch_code = w_branch_code)
         LOOP
            SELECT *
            INTO w_status, w_status
            FROM fn_finance_glbal_hist (w_cash_gl_code,
                                        rec_branch_list.branch_code,
                                        w_ason_date);
         END LOOP;

         BEGIN
            SELECT o_gl_balance
            INTO w_opening_balance
            FROM fn_finance_get_ason_glbal (COALESCE (w_branch_code, 0),
                                            w_cash_gl_code,
                                            w_ason_date - 1);
         END;

         BEGIN
            SELECT o_gl_balance
            INTO w_closing_balance
            FROM fn_finance_get_ason_glbal (COALESCE (w_branch_code, 0),
                                            w_cash_gl_code,
                                            w_ason_date);
         END;

         INSERT INTO appauth_report_parameter (parameter_name,
                                               report_name,
                                               app_user_id,
                                               parameter_values)
              VALUES ('p_closing_balance',
                      p_report_name,
                      p_app_user_id,
                      w_closing_balance);

         INSERT INTO appauth_report_parameter (parameter_name,
                                               report_name,
                                               app_user_id,
                                               parameter_values)
              VALUES ('p_opening_balance',
                      p_report_name,
                      p_app_user_id,
                      w_opening_balance);
      END;

      SELECT *
        INTO w_status, w_errm
        FROM fn_finance_query_ledger_statement (w_cash_gl_code,
                                                COALESCE (w_branch_code, 0),
                                                w_from_date,
                                                w_upto_date,
                                                p_app_user_id);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_status := 'E';
         o_errm := SQLERRM;
      END IF;
END;
$$;

-- fn_run_finance_cash_report
CREATE OR REPLACE FUNCTION fn_run_finance_cash_report(p_branch_code integer, p_from_date date, p_upto_date date, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   rec_account_list         RECORD;
   rec_date_list            RECORD;
   w_current_business_day   DATE;
   w_opening_date           DATE;
   w_ason_date              DATE;
   w_from_date              DATE;
   w_upto_date              DATE;
   w_sql_stat               TEXT := '';
   w_cash_gl_code           VARCHAR;
   w_delar_id               INTEGER;
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_closing_balance        NUMERIC (22, 2);
   w_opening_balance        NUMERIC (22, 2);
BEGIN
   BEGIN
      SELECT cash_gl_code
        INTO STRICT w_cash_gl_code
        FROM finance_application_settings;
   EXCEPTION
      WHEN NO_DATA_FOUND
      THEN
         RAISE EXCEPTION
         USING MESSAGE =
                  'Cash Ledger Is not Configured In Allication Settings!';
   END;

   IF p_from_date = p_upto_date
   THEN
      w_opening_date := p_from_date - 1;
      w_ason_date := p_from_date;
   ELSE
      w_from_date := p_from_date;
      w_upto_date := p_upto_date;
      w_opening_date := p_from_date - 1;
   END IF;

   DELETE FROM appauth_report_table_tabular
         WHERE app_user_id = p_app_user_id;

   w_sql_stat :=
         'INSERT INTO appauth_report_table_tabular (report_column1,
                                        report_column2,
                                        report_column3,
                                        report_column4,
                                        report_column5,
                                        report_column6,
                                        report_column7,
                                        report_column8,
                                        report_column9,
                                        report_column10,
                                        app_user_id)
   SELECT ROW_NUMBER () OVER (ORDER BY t.transaction_date, t.contra_gl_code)
             ROW_NUMBER,
       t.transaction_date,
       t.contra_gl_code,
       COALESCE (l.gl_name || '' ['' || l.gl_code || '']'', ''Opening Balance'')
          gl_name,
       t.cash_credit_amount,
       t.cash_debit_amount,
       t.cash_balance,
       t.bank_credit_amount,
       t.bank_debit_amount,
       t.bank_balance,
         '''
      || p_app_user_id
      || '''
  FROM (  SELECT transaction_date,
                 contra_gl_code,
                 sum (cash_credit_amount)
                    cash_credit_amount,
                 sum (cash_debit_amount)
                    cash_debit_amount,
                 sum (sum (cash_debit_amount) - sum (cash_credit_amount) )
                    OVER (ORDER BY transaction_date, contra_gl_code)
                    cash_balance,
                 sum (bank_credit_amount)
                    bank_credit_amount,
                 sum (bank_debit_amount)
                    bank_debit_amount,
                 sum (sum (bank_debit_amount) - sum (bank_credit_amount) )
                    OVER (ORDER BY transaction_date, contra_gl_code)
                    bank_balance
            FROM (SELECT '''
      || w_opening_date
      || ''' transaction_date,
                         ''00000000'' contra_gl_code,
                         cum_credit_sum cash_credit_amount,
                         cum_debit_sum cash_debit_amount,
                         0.00 bank_credit_amount,
                         0.00 bank_debit_amount
                    FROM (  SELECT b.gl_code,
                                   sum (b.cum_credit_sum) cum_credit_sum,
                                   sum (b.cum_debit_sum) cum_debit_sum
                              FROM finance_ledger_balance_hist b,
                                   (  SELECT branch_code, gl_code,
                                             max (transaction_date) transaction_date
                                        FROM finance_ledger_balance_hist t
                                       WHERE  t.transaction_date <= '''
      || w_opening_date
      || ''' and t.gl_code = '''
      || w_cash_gl_code
      || '''';


   IF p_branch_code <> 0
   THEN
      w_sql_stat := w_sql_stat || ' and branch_code = ' || p_branch_code;
   END IF;

   w_sql_stat :=
         w_sql_stat
      || ' GROUP BY branch_code, gl_code) h,
                                   finance_general_ledger l
                             WHERE     h.gl_code = b.gl_code
                                   AND h.transaction_date = b.transaction_date
                                   and h.branch_code=b.branch_code
                                   AND l.gl_code = b.gl_code
                          GROUP BY b.gl_code) og
                  UNION ALL
                  SELECT transaction_date,
                         contra_gl_code,
                         (CASE
                             WHEN tran_debit_credit = ''C'' THEN tran_amount
                             ELSE 0
                          END) cash_credit_amount,
                         (CASE
                             WHEN tran_debit_credit = ''D'' THEN tran_amount
                             ELSE 0
                          END) cash_debit_amount,
                         0.00 bank_credit_amount,
                         0.00 bank_debit_amount
                    FROM finance_transaction_details t
                   WHERE tran_gl_code = '''
      || w_cash_gl_code
      || ''' AND cancel_by IS NULL ';

   IF p_branch_code <> 0
   THEN
      w_sql_stat := w_sql_stat || ' and t.branch_code = ' || p_branch_code;
   END IF;


   IF w_from_date IS NOT NULL AND w_upto_date IS NOT NULL
   THEN
      w_sql_stat :=
            w_sql_stat
         || ' and t.transaction_date between '''
         || w_from_date
         || ''' and '''
         || w_upto_date
         || '''';
   END IF;

   IF w_ason_date IS NOT NULL
   THEN
      w_sql_stat :=
         w_sql_stat || ' and t.transaction_date = ''' || w_ason_date || '''';
   END IF;

   w_sql_stat :=
         w_sql_stat
      || '  UNION ALL
                  SELECT '''
      || w_opening_date
      || ''' transaction_date,
                         ''00000000'' contra_gl_code,
                         0.00 cash_credit_amount,
                         0.00 cash_debit_amount,
                         cum_credit_sum bank_credit_amount,
                         cum_debit_sum bank_debit_amount
                    FROM (  SELECT b.gl_code,
                                   sum (b.cum_credit_sum) cum_credit_sum,
                                   sum (b.cum_debit_sum) cum_debit_sum
                              FROM finance_ledger_balance_hist b,
                                   (  SELECT t.branch_code, t.gl_code,
                                             max (transaction_date) transaction_date
                                        FROM finance_ledger_balance_hist t,
                                             finance_cash_and_bank_ledger b
                                       WHERE  b.gl_code <> '''
      || w_cash_gl_code
      || '''AND  t.transaction_date <= '''
      || w_opening_date
      || ''' and t.gl_code = b.gl_code  AND t.branch_code = b.branch_code ';

   IF p_branch_code <> 0
   THEN
      w_sql_stat := w_sql_stat || ' and t.branch_code = ' || p_branch_code;
   END IF;

   w_sql_stat :=
         w_sql_stat
      || '  GROUP BY t.branch_code, t.gl_code) h,
                                   finance_general_ledger l
                             WHERE     h.gl_code = b.gl_code
                                   AND h.transaction_date = b.transaction_date
                                   AND l.gl_code = b.gl_code
                                   and h.branch_code=b.branch_code
                          GROUP BY b.gl_code) og
                  UNION ALL
                  SELECT t.transaction_date,
                         t.contra_gl_code,
                         0.00 cash_credit_amount,
                         0.00 cash_debit_amount,
                         (CASE
                             WHEN t.tran_debit_credit = ''C'' THEN t.tran_amount
                             ELSE 0
                          END) bank_credit_amount,
                         (CASE
                             WHEN t.tran_debit_credit = ''D'' THEN t.tran_amount
                             ELSE 0
                          END) bank_debit_amount
                    FROM finance_transaction_details t, finance_cash_and_bank_ledger b
                   WHERE     t.tran_gl_code = b.gl_code
                         AND t.branch_code = b.branch_code and b.gl_code <> '''
      || w_cash_gl_code
      || '''';

   IF p_branch_code <> 0
   THEN
      w_sql_stat := w_sql_stat || ' and t.branch_code = ' || p_branch_code;
   END IF;

   IF w_from_date IS NOT NULL AND w_upto_date IS NOT NULL
   THEN
      w_sql_stat :=
            w_sql_stat
         || ' and t.transaction_date between '''
         || w_from_date
         || ''' and '''
         || w_upto_date
         || '''';
   END IF;

   IF w_ason_date IS NOT NULL
   THEN
      w_sql_stat :=
         w_sql_stat || ' and t.transaction_date = ''' || w_ason_date || '''';
   END IF;

   w_sql_stat := w_sql_stat || '  AND cancel_by IS NULL) d
        GROUP BY transaction_date, contra_gl_code
        ORDER BY transaction_date, contra_gl_code) t
       LEFT OUTER JOIN finance_general_ledger l
          ON (l.gl_code = t.contra_gl_code)';

   ---RAISE EXCEPTION USING MESSAGE = w_sql_stat;

   EXECUTE w_sql_stat;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      o_status := 'E';
      o_errm := SQLERRM;
END;
$$;

-- fn_run_finance_ledger_balance_branch
CREATE OR REPLACE FUNCTION fn_run_finance_ledger_balance_branch(p_branch_code integer, p_report_name character, p_ason_date date, p_from_date date, p_upto_date date, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                     VARCHAR;
   w_errm                       VARCHAR;
   rec_ledger_balance           RECORD;
   rec_parent_ledger            RECORD;
   rec_parent_ledger_balance    RECORD;
   rec_ledger_list              RECORD;
   rec_cashnbank_list           RECORD;
   w_parent_ledger_balance      NUMERIC (22, 2) := 0;
   w_total_debit_sum            NUMERIC (22, 2) := 0;
   w_total_credit_sum           NUMERIC (22, 2) := 0;
   w_total_income               NUMERIC (22, 2) := 0;
   w_total_expense              NUMERIC (22, 2) := 0;
   w_total_profit_and_loss      NUMERIC (22, 2) := 0;
   w_asonday_opening_bal        NUMERIC (22, 2) := 0;
   w_month_opening_bal          NUMERIC (22, 2) := 0;
   w_quarter_opening_bal        NUMERIC (22, 2) := 0;
   w_halfyear_opening_bal       NUMERIC (22, 2) := 0;
   w_year_opening_bal           NUMERIC (22, 2) := 0;
   w_asonday_closing_bal        NUMERIC (22, 2) := 0;
   w_month_closing_bal          NUMERIC (22, 2) := 0;
   w_quarter_closing_bal        NUMERIC (22, 2) := 0;
   w_halfyear_closing_bal       NUMERIC (22, 2) := 0;
   w_year_closing_bal           NUMERIC (22, 2) := 0;
   w_ason_date                  DATE;
   w_month_start_date           DATE;
   w_month_end_date             DATE;
   w_year_start                 DATE;
   w_year_end                   DATE;

   w_stock_in_hand_ledger       VARCHAR;
   w_cost_of_good_sold_ledger   VARCHAR;
   w_stock_parent_ledger        VARCHAR;
   w_total_purchase_amount      NUMERIC (22, 2) := 0;
   w_cost_of_good_sold          NUMERIC (22, 2) := 0;
   w_total_sales_amount         NUMERIC (22, 2) := 0;
   rec_branch_list              RECORD;
   rec_product_list             RECORD;
   w_this_year_month            INTEGER;
   w_past_year_month            INTEGER;
   w_current_month              INTEGER;
   w_past_month                 INTEGER;
   w_current_year               INTEGER;
   w_past_year                  INTEGER;
   w_branch_name                VARCHAR;
   w_branch_address             VARCHAR;
   w_asset_main_gl              VARCHAR;
   w_liabilities_main_gl        VARCHAR;
   w_income_main_gl             VARCHAR;
   w_expenses_main_gl           VARCHAR;
   w_profit_and_loss_ledger     VARCHAR;
BEGIN
   w_ason_date := p_ason_date;

   IF p_ason_date IS NULL
   THEN
      w_ason_date := p_upto_date;
   END IF;

   SELECT asset_main_gl,
          liabilities_main_gl,
          income_main_gl,
          expenses_main_gl,
          profit_and_loss_ledger
     INTO w_asset_main_gl,
          w_liabilities_main_gl,
          w_income_main_gl,
          w_expenses_main_gl,
          w_profit_and_loss_ledger
     FROM finance_application_settings;

   w_month_start_date := CAST (date_trunc ('month', w_ason_date) AS DATE);
   w_month_end_date :=
      CAST (
           date_trunc ('month', w_ason_date)
         + INTERVAL '1 months'
         - INTERVAL '1 day'
            AS DATE);

   w_year_end :=
      CAST (
           date_trunc ('year', w_ason_date)
         + INTERVAL '12 months'
         - INTERVAL '1 day'
            AS DATE);

   w_year_start := CAST (date_trunc ('year', w_ason_date) AS DATE);

   IF w_year_end > w_ason_date
   THEN
      w_year_end := w_ason_date;
   END IF;

   IF w_month_end_date > w_ason_date
   THEN
      w_month_end_date := w_ason_date;
   END IF;

   ---RAISE EXCEPTION USING message = w_month_start_date;

   w_past_year_month :=
      CAST (
            TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE) - 1,
                     'YYYY')
         || TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE) - 1,
                     'MM')
            AS INTEGER);
   w_this_year_month :=
      CAST (
            TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE),
                     'YYYY')
         || TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE), 'MM')
            AS INTEGER);

   SELECT sum (total_purchase_balance) total_purchase_amount,
          sum (total_sales_balance) total_sales_amount,
          sum (cost_of_good_sold_balance) cost_of_good_sold
     INTO w_total_purchase_amount, w_total_sales_amount, w_cost_of_good_sold
     FROM sales_products_inventory_hist h,
          (  SELECT product_id, max (inv_balance_date) inv_balance_date
               FROM sales_products_inventory_hist
              WHERE inv_balance_date <= w_ason_date
           GROUP BY product_id) b
    WHERE     h.product_id = b.product_id
          AND h.inv_balance_date = b.inv_balance_date;

   w_total_profit_and_loss := w_total_sales_amount - w_cost_of_good_sold;

   DELETE FROM finance_ledger_report_param
         WHERE app_user_id = p_app_user_id;

   DELETE FROM finance_ledger_report_balance
         WHERE app_user_id = p_app_user_id;


   FOR rec_branch_list IN (SELECT *
                             FROM appauth_branch
                            WHERE branch_code = p_branch_code)
   LOOP
      SELECT w_status, w_errm
        INTO w_status, w_errm
        FROM fn_finance_balance_history (rec_branch_list.branch_code);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   END LOOP;

   INSERT INTO finance_ledger_report_param (branch_code,
                                            gl_code,
                                            gl_level,
                                            gl_name,
                                            reporting_gl_code,
                                            parent_code,
                                            gl_level_class,
                                            income_gl,
                                            expense_gl,
                                            assets_gl,
                                            liabilities_gl,
                                            is_leaf_node,
                                            maintain_by_system,
                                            sundry_flag,
                                            app_user_id)
      WITH
         RECURSIVE root_data
         AS
            (SELECT gl_code,
                    gl_name,
                    reporting_gl_code,
                    parent_code,
                    is_leaf_node,
                    income_gl,
                    expense_gl,
                    assets_gl,
                    liabilities_gl,
                    sundry_flag,
                    maintain_by_system,
                    1  AS level
               FROM finance_general_ledger
              WHERE parent_code IS NULL
             UNION ALL
             SELECT e.gl_code,
                    e.gl_name,
                    e.reporting_gl_code,
                    e.parent_code,
                    e.is_leaf_node,
                    e.income_gl,
                    e.expense_gl,
                    e.assets_gl,
                    e.liabilities_gl,
                    e.sundry_flag,
                    e.maintain_by_system,
                    c.level + 1
               FROM root_data c
                    JOIN finance_general_ledger e
                       ON e.parent_code = c.gl_code)
        SELECT p_branch_code branch_code,
               gl_code,
               level gl_level,
               gl_name,
               reporting_gl_code,
               parent_code,
                  'padding-left: '
               || 10 * level
               || 'px; '
               || (CASE
                      WHEN is_leaf_node THEN 'font-weight: normal'
                      ELSE 'font-weight: bold;'
                   END)
               || '; ' gl_level_class,
               income_gl,
               expense_gl,
               assets_gl,
               liabilities_gl,
               is_leaf_node,
               maintain_by_system,
               sundry_flag,
               p_app_user_id app_user_id
          FROM root_data
      ORDER BY reporting_gl_code, parent_code;

   IF p_report_name = 'finance_trial_balance'
   THEN
      INSERT INTO finance_ledger_report_balance (branch_code,
                                                 gl_code,
                                                 ason_credit_sum,
                                                 ason_debit_sum,
                                                 this_period_credit_sum,
                                                 this_period_debit_sum,
                                                 asof_credit_sum,
                                                 asof_debit_sum,
                                                 app_user_id)
         WITH
            opening_balance
            AS
               (  SELECT b.gl_code,
                         sum (b.cum_debit_sum) opening_debit_sum,
                         sum (b.cum_credit_sum) opening_credit_sum,
                         SUM (b.cum_credit_sum - b.cum_debit_sum) asof_gl_balance
                    FROM finance_ledger_balance_hist b,
                         (  SELECT branch_code,
                                   gl_code,
                                   max (transaction_date) transaction_date
                              FROM finance_ledger_balance_hist
                             WHERE     transaction_date < p_from_date
                                   AND branch_code = p_branch_code
                          GROUP BY gl_code, branch_code) h
                   WHERE     h.gl_code = b.gl_code
                         AND h.branch_code = b.branch_code
                         AND b.branch_code = p_branch_code
                         AND h.transaction_date = b.transaction_date
                GROUP BY b.gl_code),
            periodic_balance
            AS
               (  SELECT b.gl_code,
                         sum (b.total_debit_sum) this_period_debit_sum,
                         sum (b.total_credit_sum) this_period_credit_sum
                    FROM finance_ledger_balance_hist b
                   WHERE     b.branch_code = p_branch_code
                         AND b.transaction_date BETWEEN p_from_date
                                                    AND p_upto_date
                GROUP BY b.gl_code),
            gl_balance
            AS
               (SELECT COALESCE (b.gl_code, m.gl_code)
                          gl_code,
                       COALESCE (b.opening_debit_sum, 0)
                          opening_debit_sum,
                       COALESCE (b.opening_credit_sum, 0)
                          opening_credit_sum,
                       COALESCE (m.this_period_debit_sum, 0)
                          this_period_debit_sum,
                       COALESCE (m.this_period_credit_sum, 0)
                          this_period_credit_sum
                  FROM opening_balance b
                       FULL OUTER JOIN periodic_balance m
                          ON (b.gl_code = m.gl_code))
         SELECT p_branch_code
                   branch_code,
                COALESCE (p.gl_code, b.gl_code)
                   gl_code,
                COALESCE (opening_credit_sum, 0.00)
                   opening_credit_sum,
                COALESCE (opening_debit_sum, 0.00)
                   opening_debit_sum,
                COALESCE (this_period_credit_sum, 0.00)
                   this_period_credit_sum,
                COALESCE (this_period_debit_sum, 0.00)
                   this_period_debit_sum,
                  COALESCE (opening_credit_sum, 0.00)
                + COALESCE (this_period_credit_sum, 0.00)
                   closing_credit_sum,
                  COALESCE (opening_debit_sum, 0.00)
                + COALESCE (this_period_debit_sum, 0.00)
                   closing_debit_sum,
                p_app_user_id
                   app_user_id
           FROM gl_balance b
                FULL OUTER JOIN (SELECT *
                                   FROM finance_ledger_report_param
                                  WHERE app_user_id = p_app_user_id) p
                   ON (b.gl_code = p.gl_code);
   END IF;

   IF p_report_name = 'finance_receipt_payment'
   THEN
      DELETE FROM finance_ledger_report_param
            WHERE sundry_flag AND app_user_id = p_app_user_id;

      BEGIN
         INSERT INTO finance_ledger_report_balance (branch_code,
                                                    gl_code,
                                                    ason_credit_sum,
                                                    ason_debit_sum,
                                                    ason_gl_balance,
                                                    asof_credit_sum,
                                                    asof_debit_sum,
                                                    asof_gl_balance,
                                                    this_month_credit_sum,
                                                    this_month_debit_sum,
                                                    this_month_gl_balance,
                                                    past_month_credit_sum,
                                                    past_month_debit_sum,
                                                    past_month_gl_balance,
                                                    this_quarter_credit_sum,
                                                    this_quarter_debit_sum,
                                                    this_quarter_gl_balance,
                                                    past_quarter_credit_sum,
                                                    past_quarter_debit_sum,
                                                    past_quarter_gl_balance,
                                                    this_halfyear_credit_sum,
                                                    this_halfyear_debit_sum,
                                                    this_halfyear_gl_balance,
                                                    past_halfyear_credit_sum,
                                                    past_halfyear_debit_sum,
                                                    past_halfyear_gl_balance,
                                                    this_year_credit_sum,
                                                    this_year_debit_sum,
                                                    this_year_gl_balance,
                                                    past_year_credit_sum,
                                                    past_year_debit_sum,
                                                    past_year_gl_balance,
                                                    this_period_credit_sum,
                                                    this_period_debit_sum,
                                                    this_period_gl_balance,
                                                    app_user_id)
            WITH
               ason_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.gl_balance) ason_gl_balance,
                            sum (b.total_debit_sum) ason_debit_sum,
                            sum (b.total_credit_sum) ason_credit_sum
                       FROM finance_led_rec_pay_bal_hist b
                      WHERE     b.branch_code = p_branch_code
                            AND b.transaction_date = w_ason_date
                   GROUP BY b.gl_code),
               asof_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.cum_debit_sum) asof_debit_sum,
                            sum (b.cum_credit_sum) asof_credit_sum,
                            SUM (b.cum_credit_sum - b.cum_debit_sum) asof_gl_balance
                       FROM finance_led_rec_pay_bal_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_led_rec_pay_bal_hist
                                WHERE     branch_code = p_branch_code
                                      AND transaction_date <= w_ason_date
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               this_month_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) this_month_debit_sum,
                            sum (b.total_credit_sum) this_month_credit_sum,
                            SUM (b.gl_balance) this_month_gl_balance
                       FROM finance_led_rec_pay_bal_hist b
                      WHERE     branch_code = p_branch_code
                            AND transaction_date BETWEEN w_month_start_date
                                                     AND w_month_end_date
                   GROUP BY b.gl_code),
               this_year_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) this_year_debit_sum,
                            sum (b.total_credit_sum) this_year_credit_sum,
                            SUM (b.gl_balance) this_month_gl_balance
                       FROM finance_led_rec_pay_bal_hist b
                      WHERE     branch_code = p_branch_code
                            AND transaction_date BETWEEN w_year_start
                                                     AND w_year_end
                   GROUP BY b.gl_code)
            SELECT p_branch_code,
                   COALESCE (p.gl_code,
                             b.gl_code,
                             m.gl_code,
                             y.gl_code)
                      gl_code,
                   COALESCE (ason_credit_sum, 0.00)
                      ason_credit_sum,
                   COALESCE (ason_debit_sum, 0.00)
                      ason_debit_sum,
                   0.00
                      ason_gl_balance,
                   COALESCE (asof_credit_sum, 0.00)
                      asof_credit_sum,
                   COALESCE (asof_debit_sum, 0.00)
                      asof_debit_sum,
                   COALESCE (asof_gl_balance, 0.00)
                      asof_gl_balance,
                   COALESCE (this_month_credit_sum, 0.00)
                      this_month_credit_sum,
                   COALESCE (this_month_debit_sum, 0.00)
                      this_month_debit_sum,
                   0.00
                      this_month_gl_balance,
                   0.00
                      past_month_credit_sum,
                   0.00
                      past_month_debit_sum,
                   0.00
                      past_month_gl_balance,
                   0.00
                      this_quarter_credit_sum,
                   0.00
                      this_quarter_debit_sum,
                   0.00
                      this_quarter_gl_balance,
                   0.00
                      past_quarter_credit_sum,
                   0.00
                      past_quarter_debit_sum,
                   0.00
                      past_quarter_gl_balance,
                   0.00
                      this_halfyear_credit_sum,
                   0.00
                      this_halfyear_debit_sum,
                   0.00
                      this_halfyear_gl_balance,
                   0.00
                      past_halfyear_credit_sum,
                   0.00
                      past_halfyear_debit_sum,
                   0.00
                      past_halfyear_gl_balance,
                   COALESCE (this_year_credit_sum, 0.00)
                      this_year_credit_sum,
                   COALESCE (this_year_debit_sum, 0.00)
                      this_year_debit_sum,
                   0.00
                      this_year_gl_balance,
                   0.00
                      past_year_credit_sum,
                   0.00
                      past_year_debit_sum,
                   0.00
                      past_year_gl_balance,
                   0.00
                      this_period_credit_sum,
                   0.00
                      this_period_debit_sum,
                   0.00
                      this_period_gl_balance,
                   p_app_user_id
                      app_user_id
              FROM (SELECT *
                      FROM finance_ledger_report_param
                     WHERE app_user_id = p_app_user_id) p
                   FULL OUTER JOIN asof_day_bal o ON (p.gl_code = o.gl_code)
                   FULL OUTER JOIN this_month_bal m
                      ON (p.gl_code = m.gl_code)
                   FULL OUTER JOIN this_year_bal y ON (p.gl_code = y.gl_code)
                   FULL OUTER JOIN ason_day_bal b ON (p.gl_code = b.gl_code);
      END;
   END IF;

   IF p_report_name IN
         ('finance_asset_liabilities', 'finance_income_expenses')
   THEN
      DELETE FROM finance_ledger_report_param
            WHERE sundry_flag AND app_user_id = p_app_user_id;

      BEGIN
         INSERT INTO finance_ledger_report_balance (branch_code,
                                                    gl_code,
                                                    ason_credit_sum,
                                                    ason_debit_sum,
                                                    ason_gl_balance,
                                                    asof_credit_sum,
                                                    asof_debit_sum,
                                                    asof_gl_balance,
                                                    this_month_credit_sum,
                                                    this_month_debit_sum,
                                                    this_month_gl_balance,
                                                    past_month_credit_sum,
                                                    past_month_debit_sum,
                                                    past_month_gl_balance,
                                                    this_quarter_credit_sum,
                                                    this_quarter_debit_sum,
                                                    this_quarter_gl_balance,
                                                    past_quarter_credit_sum,
                                                    past_quarter_debit_sum,
                                                    past_quarter_gl_balance,
                                                    this_halfyear_credit_sum,
                                                    this_halfyear_debit_sum,
                                                    this_halfyear_gl_balance,
                                                    past_halfyear_credit_sum,
                                                    past_halfyear_debit_sum,
                                                    past_halfyear_gl_balance,
                                                    this_year_credit_sum,
                                                    this_year_debit_sum,
                                                    this_year_gl_balance,
                                                    past_year_credit_sum,
                                                    past_year_debit_sum,
                                                    past_year_gl_balance,
                                                    this_period_credit_sum,
                                                    this_period_debit_sum,
                                                    this_period_gl_balance,
                                                    app_user_id)
            WITH
               ason_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.gl_balance) ason_gl_balance,
                            sum (b.total_debit_sum) ason_debit_sum,
                            sum (b.total_credit_sum) ason_credit_sum
                       FROM finance_ledger_balance_hist b
                      WHERE     b.transaction_date = w_ason_date
                            AND branch_code = p_branch_code
                   GROUP BY b.gl_code),
               asof_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.cum_debit_sum) asof_debit_sum,
                            sum (b.cum_credit_sum) asof_credit_sum,
                            SUM (b.cum_credit_sum - b.cum_debit_sum) asof_gl_balance
                       FROM finance_ledger_balance_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balance_hist
                                WHERE     transaction_date <= w_ason_date
                                      AND branch_code = p_branch_code
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               past_month_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) past_month_debit_sum,
                            sum (b.total_credit_sum) past_month_credit_sum,
                            SUM (b.gl_balance) past_month_gl_balance
                       FROM finance_ledger_balmon_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balmon_hist
                                WHERE     transaction_date <=
                                          w_month_start_date - 1
                                      AND branch_code = p_branch_code
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               this_month_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) this_month_debit_sum,
                            sum (b.total_credit_sum) this_month_credit_sum,
                            SUM (b.gl_balance) this_month_gl_balance
                       FROM finance_ledger_balance_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balance_hist
                                WHERE     transaction_date <= w_month_end_date
                                      AND branch_code = p_branch_code
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               past_year_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) past_year_debit_sum,
                            sum (b.total_credit_sum) past_year_credit_sum,
                            SUM (b.gl_balance) past_year_gl_balance
                       FROM finance_ledger_balmon_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balmon_hist
                                WHERE     transaction_date <= w_year_start - 1
                                      AND branch_code = p_branch_code
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code)
            SELECT p_branch_code,
                   COALESCE (p.gl_code,
                             b.gl_code,
                             m.gl_code,
                             y.gl_code)
                      gl_code,
                   COALESCE (ason_credit_sum, 0.00)
                      ason_credit_sum,
                   COALESCE (ason_debit_sum, 0.00)
                      ason_debit_sum,
                   COALESCE (ason_gl_balance, 0.00)
                      ason_gl_balance,
                   COALESCE (asof_credit_sum, 0.00)
                      asof_credit_sum,
                   COALESCE (asof_debit_sum, 0.00)
                      asof_debit_sum,
                   COALESCE (asof_gl_balance, 0.00)
                      asof_gl_balance,
                   COALESCE (this_month_credit_sum, 0.00)
                      this_month_credit_sum,
                   COALESCE (this_month_debit_sum, 0.00)
                      this_month_debit_sum,
                   COALESCE (this_month_gl_balance, 0.00)
                      this_month_gl_balance,
                   COALESCE (past_month_credit_sum, 0.00)
                      past_month_credit_sum,
                   COALESCE (past_month_debit_sum, 0.00)
                      past_month_debit_sum,
                   COALESCE (past_month_gl_balance, 0.00)
                      past_month_gl_balance,
                   0.00
                      this_quarter_credit_sum,
                   0.00
                      this_quarter_debit_sum,
                   0.00
                      this_quarter_gl_balance,
                   0.00
                      past_quarter_credit_sum,
                   0.00
                      past_quarter_debit_sum,
                   0.00
                      past_quarter_gl_balance,
                   0.00
                      this_halfyear_credit_sum,
                   0.00
                      this_halfyear_debit_sum,
                   0.00
                      this_halfyear_gl_balance,
                   0.00
                      past_halfyear_credit_sum,
                   0.00
                      past_halfyear_debit_sum,
                   0.00
                      past_halfyear_gl_balance,
                   0.00
                      this_year_credit_sum,
                   0.00
                      this_year_debit_sum,
                   0.00
                      this_year_gl_balance,
                   COALESCE (past_year_credit_sum, 0.00)
                      past_year_credit_sum,
                   COALESCE (past_year_debit_sum, 0.00)
                      past_year_debit_sum,
                   COALESCE (past_year_gl_balance, 0.00)
                      past_year_gl_balance,
                   0.00
                      this_period_credit_sum,
                   0.00
                      this_period_debit_sum,
                   0.00
                      this_period_gl_balance,
                   p_app_user_id
                      app_user_id
              FROM (SELECT *
                      FROM finance_ledger_report_param
                     WHERE app_user_id = p_app_user_id) p
                   FULL OUTER JOIN asof_day_bal o ON (p.gl_code = o.gl_code)
                   FULL OUTER JOIN past_month_bal m
                      ON (p.gl_code = m.gl_code)
                   FULL OUTER JOIN past_year_bal y ON (p.gl_code = y.gl_code)
                   FULL OUTER JOIN this_month_bal t
                      ON (p.gl_code = t.gl_code)
                   FULL OUTER JOIN ason_day_bal b ON (p.gl_code = b.gl_code);
      END;
   END IF;

   --- Updating Parent Ledger Balance

   BEGIN
      FOR rec_parent_ledger IN (  SELECT DISTINCT gl_level, parent_code
                                    FROM finance_ledger_report_param
                                   WHERE app_user_id = p_app_user_id
                                ORDER BY gl_level DESC)
      LOOP
         FOR rec_parent_ledger_balance
            IN (SELECT sum (ason_credit_sum)
                          ason_credit_sum,
                       sum (ason_debit_sum)
                          ason_debit_sum,
                       sum (ason_gl_balance)
                          ason_gl_balance,
                       sum (asof_credit_sum)
                          asof_credit_sum,
                       sum (asof_debit_sum)
                          asof_debit_sum,
                       sum (asof_gl_balance)
                          asof_gl_balance,
                       sum (this_month_credit_sum)
                          this_month_credit_sum,
                       sum (this_month_debit_sum)
                          this_month_debit_sum,
                       sum (this_month_gl_balance)
                          this_month_gl_balance,
                       sum (past_month_credit_sum)
                          past_month_credit_sum,
                       sum (past_month_debit_sum)
                          past_month_debit_sum,
                       sum (past_month_gl_balance)
                          past_month_gl_balance,
                       sum (this_quarter_credit_sum)
                          this_quarter_credit_sum,
                       sum (this_quarter_debit_sum)
                          this_quarter_debit_sum,
                       sum (this_quarter_gl_balance)
                          this_quarter_gl_balance,
                       sum (past_quarter_credit_sum)
                          past_quarter_credit_sum,
                       sum (past_quarter_debit_sum)
                          past_quarter_debit_sum,
                       sum (past_quarter_gl_balance)
                          past_quarter_gl_balance,
                       sum (this_halfyear_credit_sum)
                          this_halfyear_credit_sum,
                       sum (this_halfyear_debit_sum)
                          this_halfyear_debit_sum,
                       sum (this_halfyear_gl_balance)
                          this_halfyear_gl_balance,
                       sum (past_halfyear_credit_sum)
                          past_halfyear_credit_sum,
                       sum (past_halfyear_debit_sum)
                          past_halfyear_debit_sum,
                       sum (past_halfyear_gl_balance)
                          past_halfyear_gl_balance,
                       sum (this_year_credit_sum)
                          this_year_credit_sum,
                       sum (this_year_debit_sum)
                          this_year_debit_sum,
                       sum (this_year_gl_balance)
                          this_year_gl_balance,
                       sum (past_year_credit_sum)
                          past_year_credit_sum,
                       sum (past_year_debit_sum)
                          past_year_debit_sum,
                       sum (past_year_gl_balance)
                          past_year_gl_balance,
                       sum (this_period_credit_sum)
                          this_period_credit_sum,
                       sum (this_period_debit_sum)
                          this_period_debit_sum,
                       sum (this_period_gl_balance)
                          this_period_gl_balance
                  FROM finance_ledger_report_balance b,
                       (SELECT *
                          FROM finance_ledger_report_param
                         WHERE app_user_id = p_app_user_id) p
                 WHERE     b.gl_code = p.gl_code
                       AND p.parent_code = rec_parent_ledger.parent_code
                       AND p.app_user_id = b.app_user_id
                       AND p.app_user_id = p_app_user_id)
         LOOP
            UPDATE finance_ledger_report_balance
               SET ason_gl_balance =
                      rec_parent_ledger_balance.ason_gl_balance,
                   ason_debit_sum = rec_parent_ledger_balance.ason_debit_sum,
                   ason_credit_sum =
                      rec_parent_ledger_balance.ason_credit_sum,
                   asof_debit_sum = rec_parent_ledger_balance.asof_debit_sum,
                   asof_credit_sum =
                      rec_parent_ledger_balance.asof_credit_sum,
                   asof_gl_balance =
                      rec_parent_ledger_balance.asof_gl_balance,
                   this_month_debit_sum =
                      rec_parent_ledger_balance.this_month_debit_sum,
                   this_month_credit_sum =
                      rec_parent_ledger_balance.this_month_credit_sum,
                   this_month_gl_balance =
                      rec_parent_ledger_balance.this_month_gl_balance,
                   past_month_debit_sum =
                      rec_parent_ledger_balance.past_month_debit_sum,
                   past_month_credit_sum =
                      rec_parent_ledger_balance.past_month_credit_sum,
                   past_month_gl_balance =
                      rec_parent_ledger_balance.past_month_gl_balance,
                   this_quarter_credit_sum =
                      rec_parent_ledger_balance.this_quarter_credit_sum,
                   this_quarter_debit_sum =
                      rec_parent_ledger_balance.this_quarter_debit_sum,
                   this_quarter_gl_balance =
                      rec_parent_ledger_balance.this_quarter_gl_balance,
                   past_quarter_credit_sum =
                      rec_parent_ledger_balance.past_quarter_credit_sum,
                   past_quarter_debit_sum =
                      rec_parent_ledger_balance.past_quarter_debit_sum,
                   past_quarter_gl_balance =
                      rec_parent_ledger_balance.past_quarter_gl_balance,
                   this_halfyear_credit_sum =
                      rec_parent_ledger_balance.this_halfyear_credit_sum,
                   this_halfyear_debit_sum =
                      rec_parent_ledger_balance.this_halfyear_debit_sum,
                   this_halfyear_gl_balance =
                      rec_parent_ledger_balance.this_halfyear_gl_balance,
                   past_halfyear_credit_sum =
                      rec_parent_ledger_balance.past_halfyear_credit_sum,
                   past_halfyear_debit_sum =
                      rec_parent_ledger_balance.past_halfyear_debit_sum,
                   past_halfyear_gl_balance =
                      rec_parent_ledger_balance.past_halfyear_gl_balance,
                   this_year_credit_sum =
                      rec_parent_ledger_balance.this_year_credit_sum,
                   this_year_debit_sum =
                      rec_parent_ledger_balance.this_year_debit_sum,
                   this_year_gl_balance =
                      rec_parent_ledger_balance.this_year_gl_balance,
                   past_year_credit_sum =
                      rec_parent_ledger_balance.past_year_credit_sum,
                   past_year_debit_sum =
                      rec_parent_ledger_balance.past_year_debit_sum,
                   past_year_gl_balance =
                      rec_parent_ledger_balance.past_year_gl_balance,
                   this_period_credit_sum =
                      rec_parent_ledger_balance.this_period_credit_sum,
                   this_period_debit_sum =
                      rec_parent_ledger_balance.this_period_debit_sum,
                   this_period_gl_balance =
                      rec_parent_ledger_balance.this_period_gl_balance
             WHERE     gl_code = rec_parent_ledger.parent_code
                   AND app_user_id = p_app_user_id;
         END LOOP;
      END LOOP;

      -- RAISE EXCEPTION USING MESSAGE = w_income_main_gl||w_expenses_main_gl;
      IF p_report_name = 'finance_asset_liabilities'
      THEN
         BEGIN
            FOR rec_parent_ledger_balance
               IN (WITH
                      income_balance
                      AS
                         (SELECT *
                           FROM finance_ledger_report_balance
                          WHERE     app_user_id = p_app_user_id
                                AND gl_code = w_income_main_gl),
                      expences_balance
                      AS
                         (SELECT *
                           FROM finance_ledger_report_balance
                          WHERE     app_user_id = p_app_user_id
                                AND gl_code = w_expenses_main_gl)
                   SELECT (i.ason_credit_sum + e.ason_credit_sum)
                             ason_credit_sum,
                          (i.ason_debit_sum + e.ason_debit_sum)
                             ason_debit_sum,
                          (i.ason_gl_balance + e.ason_gl_balance)
                             ason_gl_balance,
                          (i.asof_credit_sum + e.asof_credit_sum)
                             asof_credit_sum,
                          (i.asof_debit_sum + e.asof_debit_sum)
                             asof_debit_sum,
                          (i.asof_gl_balance + e.asof_gl_balance)
                             asof_gl_balance,
                          (i.this_month_credit_sum + e.this_month_credit_sum)
                             this_month_credit_sum,
                          (i.this_month_debit_sum + e.this_month_debit_sum)
                             this_month_debit_sum,
                          (i.this_month_gl_balance + e.this_month_gl_balance)
                             this_month_gl_balance,
                          (i.past_month_credit_sum + e.past_month_credit_sum)
                             past_month_credit_sum,
                          (i.past_month_debit_sum + e.past_month_debit_sum)
                             past_month_debit_sum,
                          (i.past_month_gl_balance + e.past_month_gl_balance)
                             past_month_gl_balance,
                          (  i.this_quarter_credit_sum
                           + e.this_quarter_credit_sum)
                             this_quarter_credit_sum,
                          (  i.this_quarter_debit_sum
                           + e.this_quarter_debit_sum)
                             this_quarter_debit_sum,
                          (  i.this_quarter_gl_balance
                           + e.this_quarter_gl_balance)
                             this_quarter_gl_balance,
                          (  i.past_quarter_credit_sum
                           + e.past_quarter_credit_sum)
                             past_quarter_credit_sum,
                          (  i.past_quarter_debit_sum
                           + e.past_quarter_debit_sum)
                             past_quarter_debit_sum,
                          (  i.past_quarter_gl_balance
                           + e.past_quarter_gl_balance)
                             past_quarter_gl_balance,
                          (  i.this_halfyear_credit_sum
                           + e.this_halfyear_credit_sum)
                             this_halfyear_credit_sum,
                          (  i.this_halfyear_debit_sum
                           + e.this_halfyear_debit_sum)
                             this_halfyear_debit_sum,
                          (  i.this_halfyear_gl_balance
                           + e.this_halfyear_gl_balance)
                             this_halfyear_gl_balance,
                          (  i.past_halfyear_credit_sum
                           + e.past_halfyear_credit_sum)
                             past_halfyear_credit_sum,
                          (  i.past_halfyear_debit_sum
                           + e.past_halfyear_debit_sum)
                             past_halfyear_debit_sum,
                          (  i.past_halfyear_gl_balance
                           + e.past_halfyear_gl_balance)
                             past_halfyear_gl_balance,
                          (i.this_year_credit_sum + e.this_year_credit_sum)
                             this_year_credit_sum,
                          (i.this_year_debit_sum + e.this_year_debit_sum)
                             this_year_debit_sum,
                          (i.this_year_gl_balance + e.this_year_gl_balance)
                             this_year_gl_balance,
                          (i.past_year_credit_sum + e.past_year_credit_sum)
                             past_year_credit_sum,
                          (i.past_year_debit_sum + e.past_year_debit_sum)
                             past_year_debit_sum,
                          (i.past_year_gl_balance + e.past_year_gl_balance)
                             past_year_gl_balance,
                          (  i.this_period_credit_sum
                           + e.this_period_credit_sum)
                             this_period_credit_sum,
                          (i.this_period_debit_sum + e.this_period_debit_sum)
                             this_period_debit_sum,
                          (  i.this_period_gl_balance
                           + e.this_period_gl_balance)
                             this_period_gl_balance
                     FROM income_balance i, expences_balance e)
            LOOP
               UPDATE finance_ledger_report_balance
                  SET ason_gl_balance =
                         rec_parent_ledger_balance.ason_gl_balance,
                      ason_debit_sum =
                         rec_parent_ledger_balance.ason_debit_sum,
                      ason_credit_sum =
                         rec_parent_ledger_balance.ason_credit_sum,
                      asof_debit_sum =
                         rec_parent_ledger_balance.asof_debit_sum,
                      asof_credit_sum =
                         rec_parent_ledger_balance.asof_credit_sum,
                      asof_gl_balance =
                         rec_parent_ledger_balance.asof_gl_balance,
                      this_month_debit_sum =
                         rec_parent_ledger_balance.this_month_debit_sum,
                      this_month_credit_sum =
                         rec_parent_ledger_balance.this_month_credit_sum,
                      this_month_gl_balance =
                         rec_parent_ledger_balance.this_month_gl_balance,
                      past_month_debit_sum =
                         rec_parent_ledger_balance.past_month_debit_sum,
                      past_month_credit_sum =
                         rec_parent_ledger_balance.past_month_credit_sum,
                      past_month_gl_balance =
                         rec_parent_ledger_balance.past_month_gl_balance,
                      this_quarter_credit_sum =
                         rec_parent_ledger_balance.this_quarter_credit_sum,
                      this_quarter_debit_sum =
                         rec_parent_ledger_balance.this_quarter_debit_sum,
                      this_quarter_gl_balance =
                         rec_parent_ledger_balance.this_quarter_gl_balance,
                      past_quarter_credit_sum =
                         rec_parent_ledger_balance.past_quarter_credit_sum,
                      past_quarter_debit_sum =
                         rec_parent_ledger_balance.past_quarter_debit_sum,
                      past_quarter_gl_balance =
                         rec_parent_ledger_balance.past_quarter_gl_balance,
                      this_halfyear_credit_sum =
                         rec_parent_ledger_balance.this_halfyear_credit_sum,
                      this_halfyear_debit_sum =
                         rec_parent_ledger_balance.this_halfyear_debit_sum,
                      this_halfyear_gl_balance =
                         rec_parent_ledger_balance.this_halfyear_gl_balance,
                      past_halfyear_credit_sum =
                         rec_parent_ledger_balance.past_halfyear_credit_sum,
                      past_halfyear_debit_sum =
                         rec_parent_ledger_balance.past_halfyear_debit_sum,
                      past_halfyear_gl_balance =
                         rec_parent_ledger_balance.past_halfyear_gl_balance,
                      this_year_credit_sum =
                         rec_parent_ledger_balance.this_year_credit_sum,
                      this_year_debit_sum =
                         rec_parent_ledger_balance.this_year_debit_sum,
                      this_year_gl_balance =
                         rec_parent_ledger_balance.this_year_gl_balance,
                      past_year_credit_sum =
                         rec_parent_ledger_balance.past_year_credit_sum,
                      past_year_debit_sum =
                         rec_parent_ledger_balance.past_year_debit_sum,
                      past_year_gl_balance =
                         rec_parent_ledger_balance.past_year_gl_balance,
                      this_period_credit_sum =
                         rec_parent_ledger_balance.this_period_credit_sum,
                      this_period_debit_sum =
                         rec_parent_ledger_balance.this_period_debit_sum,
                      this_period_gl_balance =
                         rec_parent_ledger_balance.this_period_gl_balance
                WHERE     gl_code = w_profit_and_loss_ledger
                      AND app_user_id = p_app_user_id;
            END LOOP;
         END;
      END IF;

      --- Updating Parent Ledger agin for profit loss balance effect

      BEGIN
         FOR rec_parent_ledger IN (  SELECT DISTINCT gl_level, parent_code
                                       FROM finance_ledger_report_param
                                      WHERE app_user_id = p_app_user_id
                                   ORDER BY gl_level DESC)
         LOOP
            FOR rec_parent_ledger_balance
               IN (SELECT sum (ason_credit_sum)
                             ason_credit_sum,
                          sum (ason_debit_sum)
                             ason_debit_sum,
                          sum (ason_gl_balance)
                             ason_gl_balance,
                          sum (asof_credit_sum)
                             asof_credit_sum,
                          sum (asof_debit_sum)
                             asof_debit_sum,
                          sum (asof_gl_balance)
                             asof_gl_balance,
                          sum (this_month_credit_sum)
                             this_month_credit_sum,
                          sum (this_month_debit_sum)
                             this_month_debit_sum,
                          sum (this_month_gl_balance)
                             this_month_gl_balance,
                          sum (past_month_credit_sum)
                             past_month_credit_sum,
                          sum (past_month_debit_sum)
                             past_month_debit_sum,
                          sum (past_month_gl_balance)
                             past_month_gl_balance,
                          sum (this_quarter_credit_sum)
                             this_quarter_credit_sum,
                          sum (this_quarter_debit_sum)
                             this_quarter_debit_sum,
                          sum (this_quarter_gl_balance)
                             this_quarter_gl_balance,
                          sum (past_quarter_credit_sum)
                             past_quarter_credit_sum,
                          sum (past_quarter_debit_sum)
                             past_quarter_debit_sum,
                          sum (past_quarter_gl_balance)
                             past_quarter_gl_balance,
                          sum (this_halfyear_credit_sum)
                             this_halfyear_credit_sum,
                          sum (this_halfyear_debit_sum)
                             this_halfyear_debit_sum,
                          sum (this_halfyear_gl_balance)
                             this_halfyear_gl_balance,
                          sum (past_halfyear_credit_sum)
                             past_halfyear_credit_sum,
                          sum (past_halfyear_debit_sum)
                             past_halfyear_debit_sum,
                          sum (past_halfyear_gl_balance)
                             past_halfyear_gl_balance,
                          sum (this_year_credit_sum)
                             this_year_credit_sum,
                          sum (this_year_debit_sum)
                             this_year_debit_sum,
                          sum (this_year_gl_balance)
                             this_year_gl_balance,
                          sum (past_year_credit_sum)
                             past_year_credit_sum,
                          sum (past_year_debit_sum)
                             past_year_debit_sum,
                          sum (past_year_gl_balance)
                             past_year_gl_balance,
                          sum (this_period_credit_sum)
                             this_period_credit_sum,
                          sum (this_period_debit_sum)
                             this_period_debit_sum,
                          sum (this_period_gl_balance)
                             this_period_gl_balance
                     FROM finance_ledger_report_balance b,
                          (SELECT *
                             FROM finance_ledger_report_param
                            WHERE app_user_id = p_app_user_id) p
                    WHERE     b.gl_code = p.gl_code
                          AND p.parent_code = rec_parent_ledger.parent_code
                          AND p.app_user_id = b.app_user_id
                          AND p.app_user_id = p_app_user_id)
            LOOP
               UPDATE finance_ledger_report_balance
                  SET ason_gl_balance =
                         rec_parent_ledger_balance.ason_gl_balance,
                      ason_debit_sum =
                         rec_parent_ledger_balance.ason_debit_sum,
                      ason_credit_sum =
                         rec_parent_ledger_balance.ason_credit_sum,
                      asof_debit_sum =
                         rec_parent_ledger_balance.asof_debit_sum,
                      asof_credit_sum =
                         rec_parent_ledger_balance.asof_credit_sum,
                      asof_gl_balance =
                         rec_parent_ledger_balance.asof_gl_balance,
                      this_month_debit_sum =
                         rec_parent_ledger_balance.this_month_debit_sum,
                      this_month_credit_sum =
                         rec_parent_ledger_balance.this_month_credit_sum,
                      this_month_gl_balance =
                         rec_parent_ledger_balance.this_month_gl_balance,
                      past_month_debit_sum =
                         rec_parent_ledger_balance.past_month_debit_sum,
                      past_month_credit_sum =
                         rec_parent_ledger_balance.past_month_credit_sum,
                      past_month_gl_balance =
                         rec_parent_ledger_balance.past_month_gl_balance,
                      this_quarter_credit_sum =
                         rec_parent_ledger_balance.this_quarter_credit_sum,
                      this_quarter_debit_sum =
                         rec_parent_ledger_balance.this_quarter_debit_sum,
                      this_quarter_gl_balance =
                         rec_parent_ledger_balance.this_quarter_gl_balance,
                      past_quarter_credit_sum =
                         rec_parent_ledger_balance.past_quarter_credit_sum,
                      past_quarter_debit_sum =
                         rec_parent_ledger_balance.past_quarter_debit_sum,
                      past_quarter_gl_balance =
                         rec_parent_ledger_balance.past_quarter_gl_balance,
                      this_halfyear_credit_sum =
                         rec_parent_ledger_balance.this_halfyear_credit_sum,
                      this_halfyear_debit_sum =
                         rec_parent_ledger_balance.this_halfyear_debit_sum,
                      this_halfyear_gl_balance =
                         rec_parent_ledger_balance.this_halfyear_gl_balance,
                      past_halfyear_credit_sum =
                         rec_parent_ledger_balance.past_halfyear_credit_sum,
                      past_halfyear_debit_sum =
                         rec_parent_ledger_balance.past_halfyear_debit_sum,
                      past_halfyear_gl_balance =
                         rec_parent_ledger_balance.past_halfyear_gl_balance,
                      this_year_credit_sum =
                         rec_parent_ledger_balance.this_year_credit_sum,
                      this_year_debit_sum =
                         rec_parent_ledger_balance.this_year_debit_sum,
                      this_year_gl_balance =
                         rec_parent_ledger_balance.this_year_gl_balance,
                      past_year_credit_sum =
                         rec_parent_ledger_balance.past_year_credit_sum,
                      past_year_debit_sum =
                         rec_parent_ledger_balance.past_year_debit_sum,
                      past_year_gl_balance =
                         rec_parent_ledger_balance.past_year_gl_balance,
                      this_period_credit_sum =
                         rec_parent_ledger_balance.this_period_credit_sum,
                      this_period_debit_sum =
                         rec_parent_ledger_balance.this_period_debit_sum,
                      this_period_gl_balance =
                         rec_parent_ledger_balance.this_period_gl_balance
                WHERE     gl_code = rec_parent_ledger.parent_code
                      AND app_user_id = p_app_user_id;
            END LOOP;
         END LOOP;
      END;


      IF p_report_name = 'finance_receipt_payment'
      THEN
         FOR rec_cashnbank_list IN (SELECT gl_code
                                      FROM finance_cash_and_bank_ledger
                                     WHERE is_active)
         LOOP
            SELECT o_gl_balance
            INTO w_asonday_opening_bal
            FROM fn_finance_get_ason_glbal (p_branch_code,
                                            rec_cashnbank_list.gl_code,
                                            w_ason_date - 1);

            SELECT o_gl_balance
            INTO w_month_opening_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (date_trunc ('month', w_ason_date) AS DATE) - 1);

            SELECT o_gl_balance
            INTO w_year_opening_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (date_trunc ('year', w_ason_date) AS DATE) - 1);


            SELECT o_gl_balance
            INTO w_asonday_closing_bal
            FROM fn_finance_get_ason_glbal (p_branch_code,
                                            rec_cashnbank_list.gl_code,
                                            w_ason_date);

            SELECT o_gl_balance
            INTO w_month_closing_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (
                         date_trunc ('month', w_ason_date)
                       + INTERVAL '1 months'
                       - INTERVAL '1 day'
                          AS DATE));

            SELECT o_gl_balance
            INTO w_year_closing_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (
                         date_trunc ('year', w_ason_date)
                       + INTERVAL '12 months'
                       - INTERVAL '1 day'
                          AS DATE));

            UPDATE finance_ledger_report_balance
               SET ason_credit_sum = w_asonday_opening_bal,
                   asof_credit_sum = NULL,
                   this_month_credit_sum = w_month_opening_bal,
                   this_year_credit_sum = w_year_opening_bal,
                   ason_debit_sum = w_asonday_closing_bal,
                   asof_debit_sum = NULL,
                   this_month_debit_sum = w_month_closing_bal,
                   this_year_debit_sum = w_year_closing_bal
             WHERE     gl_code = rec_cashnbank_list.gl_code
                   AND app_user_id = p_app_user_id;
         END LOOP;
      END IF;


      FOR rec_parent_ledger_balance
         IN (SELECT *
              FROM finance_ledger_report_balance
             WHERE     app_user_id = p_app_user_id
                   AND gl_code <> w_profit_and_loss_ledger)
      LOOP
         UPDATE finance_ledger_report_balance
            SET ason_gl_balance =
                   abs (rec_parent_ledger_balance.ason_gl_balance),
                ason_debit_sum =
                   abs (rec_parent_ledger_balance.ason_debit_sum),
                ason_credit_sum =
                   abs (rec_parent_ledger_balance.ason_credit_sum),
                asof_debit_sum =
                   abs (rec_parent_ledger_balance.asof_debit_sum),
                asof_credit_sum =
                   abs (rec_parent_ledger_balance.asof_credit_sum),
                asof_gl_balance =
                   abs (rec_parent_ledger_balance.asof_gl_balance),
                this_month_debit_sum =
                   abs (rec_parent_ledger_balance.this_month_debit_sum),
                this_month_credit_sum =
                   abs (rec_parent_ledger_balance.this_month_credit_sum),
                this_month_gl_balance =
                   abs (rec_parent_ledger_balance.this_month_gl_balance),
                past_month_debit_sum =
                   abs (rec_parent_ledger_balance.past_month_debit_sum),
                past_month_credit_sum =
                   abs (rec_parent_ledger_balance.past_month_credit_sum),
                past_month_gl_balance =
                   abs (rec_parent_ledger_balance.past_month_gl_balance),
                this_quarter_credit_sum =
                   abs (rec_parent_ledger_balance.this_quarter_credit_sum),
                this_quarter_debit_sum =
                   abs (rec_parent_ledger_balance.this_quarter_debit_sum),
                this_quarter_gl_balance =
                   abs (rec_parent_ledger_balance.this_quarter_gl_balance),
                past_quarter_credit_sum =
                   abs (rec_parent_ledger_balance.past_quarter_credit_sum),
                past_quarter_debit_sum =
                   abs (rec_parent_ledger_balance.past_quarter_debit_sum),
                past_quarter_gl_balance =
                   abs (rec_parent_ledger_balance.past_quarter_gl_balance),
                this_halfyear_credit_sum =
                   abs (rec_parent_ledger_balance.this_halfyear_credit_sum),
                this_halfyear_debit_sum =
                   abs (rec_parent_ledger_balance.this_halfyear_debit_sum),
                this_halfyear_gl_balance =
                   abs (rec_parent_ledger_balance.this_halfyear_gl_balance),
                past_halfyear_credit_sum =
                   abs (rec_parent_ledger_balance.past_halfyear_credit_sum),
                past_halfyear_debit_sum =
                   abs (rec_parent_ledger_balance.past_halfyear_debit_sum),
                past_halfyear_gl_balance =
                   abs (rec_parent_ledger_balance.past_halfyear_gl_balance),
                this_year_credit_sum =
                   abs (rec_parent_ledger_balance.this_year_credit_sum),
                this_year_debit_sum =
                   abs (rec_parent_ledger_balance.this_year_debit_sum),
                this_year_gl_balance =
                   abs (rec_parent_ledger_balance.this_year_gl_balance),
                past_year_credit_sum =
                   abs (rec_parent_ledger_balance.past_year_credit_sum),
                past_year_debit_sum =
                   abs (rec_parent_ledger_balance.past_year_debit_sum),
                past_year_gl_balance =
                   abs (rec_parent_ledger_balance.past_year_gl_balance),
                this_period_credit_sum =
                   abs (rec_parent_ledger_balance.this_period_credit_sum),
                this_period_debit_sum =
                   abs (rec_parent_ledger_balance.this_period_debit_sum),
                this_period_gl_balance =
                   abs (rec_parent_ledger_balance.this_period_gl_balance)
          WHERE     gl_code = rec_parent_ledger_balance.gl_code
                AND app_user_id = p_app_user_id;
      END LOOP;
   END;

   IF p_report_name = 'finance_receipt_payment'
   THEN
      SELECT *
        INTO w_status, w_errm
        FROM fn_run_finance_ledger_receipt_payment (p_app_user_id);
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_run_finance_ledger_balance_headoffice
CREATE OR REPLACE FUNCTION fn_run_finance_ledger_balance_headoffice(p_branch_code integer, p_report_name character, p_ason_date date, p_from_date date, p_upto_date date, p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                     VARCHAR;
   w_errm                       VARCHAR;
   rec_ledger_balance           RECORD;
   rec_parent_ledger            RECORD;
   rec_parent_ledger_balance    RECORD;
   rec_ledger_list              RECORD;
   rec_cashnbank_list           RECORD;
   w_parent_ledger_balance      NUMERIC (22, 2) := 0;
   w_total_debit_sum            NUMERIC (22, 2) := 0;
   w_total_credit_sum           NUMERIC (22, 2) := 0;
   w_total_income               NUMERIC (22, 2) := 0;
   w_total_expense              NUMERIC (22, 2) := 0;
   w_total_profit_and_loss      NUMERIC (22, 2) := 0;
   w_asonday_opening_bal        NUMERIC (22, 2) := 0;
   w_month_opening_bal          NUMERIC (22, 2) := 0;
   w_quarter_opening_bal        NUMERIC (22, 2) := 0;
   w_halfyear_opening_bal       NUMERIC (22, 2) := 0;
   w_year_opening_bal           NUMERIC (22, 2) := 0;
   w_asonday_closing_bal        NUMERIC (22, 2) := 0;
   w_month_closing_bal          NUMERIC (22, 2) := 0;
   w_quarter_closing_bal        NUMERIC (22, 2) := 0;
   w_halfyear_closing_bal       NUMERIC (22, 2) := 0;
   w_year_closing_bal           NUMERIC (22, 2) := 0;
   w_ason_date                  DATE;
   w_month_start_date           DATE;
   w_month_end_date             DATE;
   w_stock_in_hand_ledger       VARCHAR;
   w_cost_of_good_sold_ledger   VARCHAR;
   w_stock_parent_ledger        VARCHAR;
   w_total_purchase_amount      NUMERIC (22, 2) := 0;
   w_cost_of_good_sold          NUMERIC (22, 2) := 0;
   w_total_sales_amount         NUMERIC (22, 2) := 0;
   rec_branch_list              RECORD;
   rec_product_list             RECORD;
   w_this_year_month            INTEGER;
   w_past_year_month            INTEGER;
   w_year_start                 DATE;
   w_year_end                   DATE;

   w_current_month              INTEGER;
   w_past_month                 INTEGER;
   w_current_year               INTEGER;
   w_past_year                  INTEGER;
   w_branch_name                VARCHAR;
   w_branch_address             VARCHAR;
   w_asset_main_gl              VARCHAR;
   w_liabilities_main_gl        VARCHAR;
   w_income_main_gl             VARCHAR;
   w_expenses_main_gl           VARCHAR;
   w_profit_and_loss_ledger     VARCHAR;
BEGIN
   w_ason_date := p_ason_date;

   IF p_ason_date IS NULL
   THEN
      w_ason_date := p_upto_date;
   END IF;

   SELECT asset_main_gl,
          liabilities_main_gl,
          income_main_gl,
          expenses_main_gl,
          profit_and_loss_ledger
     INTO w_asset_main_gl,
          w_liabilities_main_gl,
          w_income_main_gl,
          w_expenses_main_gl,
          w_profit_and_loss_ledger
     FROM finance_application_settings;

   w_month_start_date := CAST (date_trunc ('month', w_ason_date) AS DATE);
   w_month_end_date :=
      CAST (
           date_trunc ('month', w_ason_date)
         + INTERVAL '1 months'
         - INTERVAL '1 day'
            AS DATE);

   w_past_year_month :=
      CAST (
            TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE) - 1,
                     'YYYY')
         || TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE) - 1,
                     'MM')
            AS INTEGER);
   w_this_year_month :=
      CAST (
            TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE),
                     'YYYY')
         || TO_CHAR (CAST (date_trunc ('month', w_ason_date) AS DATE), 'MM')
            AS INTEGER);

   w_year_end :=
      CAST (
           date_trunc ('year', w_ason_date)
         + INTERVAL '12 months'
         - INTERVAL '1 day'
            AS DATE);

   w_year_start := CAST (date_trunc ('year', w_ason_date) AS DATE);

   IF w_year_end > w_ason_date
   THEN
      w_year_end := w_ason_date;
   END IF;

   IF w_month_end_date > w_ason_date
   THEN
      w_month_end_date := w_ason_date;
   END IF;

   ---RAISE EXCEPTION USING message = w_month_start_date;

   SELECT sum (total_purchase_balance) total_purchase_amount,
          sum (total_sales_balance) total_sales_amount,
          sum (cost_of_good_sold_balance) cost_of_good_sold
     INTO w_total_purchase_amount, w_total_sales_amount, w_cost_of_good_sold
     FROM sales_products_inventory_hist h,
          (  SELECT product_id, max (inv_balance_date) inv_balance_date
               FROM sales_products_inventory_hist
              WHERE inv_balance_date <= w_ason_date
           GROUP BY product_id) b
    WHERE     h.product_id = b.product_id
          AND h.inv_balance_date = b.inv_balance_date;

   w_total_profit_and_loss := w_total_sales_amount - w_cost_of_good_sold;

   DELETE FROM finance_ledger_report_param
         WHERE app_user_id = p_app_user_id;

   DELETE FROM finance_ledger_report_balance
         WHERE app_user_id = p_app_user_id;


   FOR rec_branch_list IN (SELECT * FROM appauth_branch)
   LOOP
      SELECT w_status, w_errm
        INTO w_status, w_errm
        FROM fn_finance_balance_history (rec_branch_list.branch_code);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   END LOOP;

   INSERT INTO finance_ledger_report_param (branch_code,
                                            gl_code,
                                            gl_level,
                                            gl_name,
                                            reporting_gl_code,
                                            parent_code,
                                            gl_level_class,
                                            income_gl,
                                            expense_gl,
                                            assets_gl,
                                            liabilities_gl,
                                            is_leaf_node,
                                            maintain_by_system,
                                            sundry_flag,
                                            app_user_id)
      WITH
         RECURSIVE root_data
         AS
            (SELECT gl_code,
                    gl_name,
                    reporting_gl_code,
                    parent_code,
                    is_leaf_node,
                    income_gl,
                    expense_gl,
                    assets_gl,
                    liabilities_gl,
                    sundry_flag,
                    maintain_by_system,
                    1  AS level
               FROM finance_general_ledger
              WHERE parent_code IS NULL
             UNION ALL
             SELECT e.gl_code,
                    e.gl_name,
                    e.reporting_gl_code,
                    e.parent_code,
                    e.is_leaf_node,
                    e.income_gl,
                    e.expense_gl,
                    e.assets_gl,
                    e.liabilities_gl,
                    e.sundry_flag,
                    e.maintain_by_system,
                    c.level + 1
               FROM root_data c
                    JOIN finance_general_ledger e
                       ON e.parent_code = c.gl_code)
        SELECT p_branch_code branch_code,
               gl_code,
               level gl_level,
               gl_name,
               reporting_gl_code,
               parent_code,
                  'padding-left: '
               || 10 * level
               || 'px; '
               || (CASE
                      WHEN is_leaf_node THEN 'font-weight: normal'
                      ELSE 'font-weight: bold;'
                   END)
               || '; ' gl_level_class,
               income_gl,
               expense_gl,
               assets_gl,
               liabilities_gl,
               is_leaf_node,
               maintain_by_system,
               sundry_flag,
               p_app_user_id app_user_id
          FROM root_data
      ORDER BY reporting_gl_code, parent_code;

   BEGIN
      FOR rec_ledger_list IN (SELECT DISTINCT branch_code, gl_code
                                FROM finance_ledger_balance)
      LOOP
         SELECT *
         INTO w_status, w_status
         FROM fn_finance_glbal_hist (rec_ledger_list.gl_code,
                                     rec_ledger_list.branch_code,
                                     w_ason_date);
      END LOOP;
   END;

   IF p_report_name = 'finance_trial_balance'
   THEN
      INSERT INTO finance_ledger_report_balance (branch_code,
                                                 gl_code,
                                                 ason_credit_sum,
                                                 ason_debit_sum,
                                                 this_period_credit_sum,
                                                 this_period_debit_sum,
                                                 asof_credit_sum,
                                                 asof_debit_sum,
                                                 app_user_id)
         WITH
            opening_balance
            AS
               (  SELECT b.gl_code,
                         sum (b.cum_debit_sum) opening_debit_sum,
                         sum (b.cum_credit_sum) opening_credit_sum,
                         SUM (b.cum_credit_sum - b.cum_debit_sum) asof_gl_balance
                    FROM finance_ledger_balance_hist b,
                         (  SELECT branch_code,
                                   gl_code,
                                   max (transaction_date) transaction_date
                              FROM finance_ledger_balance_hist
                             WHERE transaction_date < p_from_date
                          GROUP BY branch_code, gl_code) h
                   WHERE     h.gl_code = b.gl_code
                         AND h.branch_code = b.branch_code
                         AND h.transaction_date = b.transaction_date
                GROUP BY b.gl_code),
            periodic_balance
            AS
               (  SELECT b.gl_code,
                         sum (b.total_debit_sum) this_period_debit_sum,
                         sum (b.total_credit_sum) this_period_credit_sum
                    FROM finance_ledger_balance_hist b
                   WHERE b.transaction_date BETWEEN p_from_date AND p_upto_date
                GROUP BY b.gl_code),
            gl_balance
            AS
               (SELECT COALESCE (b.gl_code, m.gl_code)
                          gl_code,
                       COALESCE (b.opening_debit_sum, 0)
                          opening_debit_sum,
                       COALESCE (b.opening_credit_sum, 0)
                          opening_credit_sum,
                       COALESCE (m.this_period_debit_sum, 0)
                          this_period_debit_sum,
                       COALESCE (m.this_period_credit_sum, 0)
                          this_period_credit_sum
                  FROM opening_balance b
                       FULL OUTER JOIN periodic_balance m
                          ON (b.gl_code = m.gl_code))
         SELECT p_branch_code
                   branch_code,
                COALESCE (p.gl_code, b.gl_code)
                   gl_code,
                COALESCE (opening_credit_sum, 0.00)
                   opening_credit_sum,
                COALESCE (opening_debit_sum, 0.00)
                   opening_debit_sum,
                COALESCE (this_period_credit_sum, 0.00)
                   this_period_credit_sum,
                COALESCE (this_period_debit_sum, 0.00)
                   this_period_debit_sum,
                  COALESCE (opening_credit_sum, 0.00)
                + COALESCE (this_period_credit_sum, 0.00)
                   closing_credit_sum,
                  COALESCE (opening_debit_sum, 0.00)
                + COALESCE (this_period_debit_sum, 0.00)
                   closing_debit_sum,
                p_app_user_id
                   app_user_id
           FROM gl_balance b
                FULL OUTER JOIN (SELECT *
                                   FROM finance_ledger_report_param
                                  WHERE app_user_id = p_app_user_id) p
                   ON (b.gl_code = p.gl_code);
   END IF;

   IF p_report_name = 'finance_receipt_payment'
   THEN
      DELETE FROM finance_ledger_report_param
            WHERE sundry_flag AND app_user_id = p_app_user_id;

      BEGIN
         INSERT INTO finance_ledger_report_balance (branch_code,
                                                    gl_code,
                                                    ason_credit_sum,
                                                    ason_debit_sum,
                                                    ason_gl_balance,
                                                    asof_credit_sum,
                                                    asof_debit_sum,
                                                    asof_gl_balance,
                                                    this_month_credit_sum,
                                                    this_month_debit_sum,
                                                    this_month_gl_balance,
                                                    past_month_credit_sum,
                                                    past_month_debit_sum,
                                                    past_month_gl_balance,
                                                    this_quarter_credit_sum,
                                                    this_quarter_debit_sum,
                                                    this_quarter_gl_balance,
                                                    past_quarter_credit_sum,
                                                    past_quarter_debit_sum,
                                                    past_quarter_gl_balance,
                                                    this_halfyear_credit_sum,
                                                    this_halfyear_debit_sum,
                                                    this_halfyear_gl_balance,
                                                    past_halfyear_credit_sum,
                                                    past_halfyear_debit_sum,
                                                    past_halfyear_gl_balance,
                                                    this_year_credit_sum,
                                                    this_year_debit_sum,
                                                    this_year_gl_balance,
                                                    past_year_credit_sum,
                                                    past_year_debit_sum,
                                                    past_year_gl_balance,
                                                    this_period_credit_sum,
                                                    this_period_debit_sum,
                                                    this_period_gl_balance,
                                                    app_user_id)
            WITH
               ason_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.gl_balance) ason_gl_balance,
                            sum (b.total_debit_sum) ason_debit_sum,
                            sum (b.total_credit_sum) ason_credit_sum
                       FROM finance_led_rec_pay_bal_hist b
                      WHERE b.transaction_date = w_ason_date
                   GROUP BY b.gl_code),
               asof_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.cum_debit_sum) asof_debit_sum,
                            sum (b.cum_credit_sum) asof_credit_sum,
                            SUM (b.cum_credit_sum - b.cum_debit_sum) asof_gl_balance
                       FROM finance_led_rec_pay_bal_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_led_rec_pay_bal_hist
                                WHERE transaction_date <= w_ason_date
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               this_month_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) this_month_debit_sum,
                            sum (b.total_credit_sum) this_month_credit_sum,
                            SUM (b.gl_balance) this_month_gl_balance
                       FROM finance_led_rec_pay_bal_hist b
                      WHERE transaction_date BETWEEN w_month_start_date
                                                 AND w_month_end_date
                   GROUP BY b.gl_code),
               this_year_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) this_year_debit_sum,
                            sum (b.total_credit_sum) this_year_credit_sum,
                            SUM (b.gl_balance) this_month_gl_balance
                       FROM finance_led_rec_pay_bal_hist b
                      WHERE transaction_date BETWEEN w_year_start
                                                 AND w_year_end
                   GROUP BY b.gl_code)
            SELECT p_branch_code,
                   COALESCE (p.gl_code,
                             b.gl_code,
                             m.gl_code,
                             y.gl_code)
                      gl_code,
                   COALESCE (ason_credit_sum, 0.00)
                      ason_credit_sum,
                   COALESCE (ason_debit_sum, 0.00)
                      ason_debit_sum,
                   0.00
                      ason_gl_balance,
                   COALESCE (asof_credit_sum, 0.00)
                      asof_credit_sum,
                   COALESCE (asof_debit_sum, 0.00)
                      asof_debit_sum,
                   COALESCE (asof_gl_balance, 0.00)
                      asof_gl_balance,
                   COALESCE (this_month_credit_sum, 0.00)
                      this_month_credit_sum,
                   COALESCE (this_month_debit_sum, 0.00)
                      this_month_debit_sum,
                   0.00
                      this_month_gl_balance,
                   0.00
                      past_month_credit_sum,
                   0.00
                      past_month_debit_sum,
                   0.00
                      past_month_gl_balance,
                   0.00
                      this_quarter_credit_sum,
                   0.00
                      this_quarter_debit_sum,
                   0.00
                      this_quarter_gl_balance,
                   0.00
                      past_quarter_credit_sum,
                   0.00
                      past_quarter_debit_sum,
                   0.00
                      past_quarter_gl_balance,
                   0.00
                      this_halfyear_credit_sum,
                   0.00
                      this_halfyear_debit_sum,
                   0.00
                      this_halfyear_gl_balance,
                   0.00
                      past_halfyear_credit_sum,
                   0.00
                      past_halfyear_debit_sum,
                   0.00
                      past_halfyear_gl_balance,
                   COALESCE (this_year_credit_sum, 0.00)
                      this_year_credit_sum,
                   COALESCE (this_year_debit_sum, 0.00)
                      this_year_debit_sum,
                   0.00
                      this_year_gl_balance,
                   0.00
                      past_year_credit_sum,
                   0.00
                      past_year_debit_sum,
                   0.00
                      past_year_gl_balance,
                   0.00
                      this_period_credit_sum,
                   0.00
                      this_period_debit_sum,
                   0.00
                      this_period_gl_balance,
                   p_app_user_id
                      app_user_id
              FROM (SELECT *
                      FROM finance_ledger_report_param
                     WHERE app_user_id = p_app_user_id) p
                   FULL OUTER JOIN asof_day_bal o ON (p.gl_code = o.gl_code)
                   FULL OUTER JOIN this_month_bal m
                      ON (p.gl_code = m.gl_code)
                   FULL OUTER JOIN this_year_bal y ON (p.gl_code = y.gl_code)
                   FULL OUTER JOIN ason_day_bal b ON (p.gl_code = b.gl_code);
      END;
   END IF;

   IF p_report_name IN
         ('finance_asset_liabilities', 'finance_income_expenses')
   THEN
      DELETE FROM finance_ledger_report_param
            WHERE sundry_flag AND app_user_id = p_app_user_id;

      BEGIN
         INSERT INTO finance_ledger_report_balance (branch_code,
                                                    gl_code,
                                                    ason_credit_sum,
                                                    ason_debit_sum,
                                                    ason_gl_balance,
                                                    asof_credit_sum,
                                                    asof_debit_sum,
                                                    asof_gl_balance,
                                                    this_month_credit_sum,
                                                    this_month_debit_sum,
                                                    this_month_gl_balance,
                                                    past_month_credit_sum,
                                                    past_month_debit_sum,
                                                    past_month_gl_balance,
                                                    this_quarter_credit_sum,
                                                    this_quarter_debit_sum,
                                                    this_quarter_gl_balance,
                                                    past_quarter_credit_sum,
                                                    past_quarter_debit_sum,
                                                    past_quarter_gl_balance,
                                                    this_halfyear_credit_sum,
                                                    this_halfyear_debit_sum,
                                                    this_halfyear_gl_balance,
                                                    past_halfyear_credit_sum,
                                                    past_halfyear_debit_sum,
                                                    past_halfyear_gl_balance,
                                                    this_year_credit_sum,
                                                    this_year_debit_sum,
                                                    this_year_gl_balance,
                                                    past_year_credit_sum,
                                                    past_year_debit_sum,
                                                    past_year_gl_balance,
                                                    this_period_credit_sum,
                                                    this_period_debit_sum,
                                                    this_period_gl_balance,
                                                    app_user_id)
            WITH
               ason_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.gl_balance) ason_gl_balance,
                            sum (b.total_debit_sum) ason_debit_sum,
                            sum (b.total_credit_sum) ason_credit_sum
                       FROM finance_ledger_balance_hist b
                      WHERE b.transaction_date = w_ason_date
                   GROUP BY b.gl_code),
               asof_day_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.cum_debit_sum) asof_debit_sum,
                            sum (b.cum_credit_sum) asof_credit_sum,
                            SUM (b.cum_credit_sum - b.cum_debit_sum) asof_gl_balance
                       FROM finance_ledger_balance_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balance_hist
                                WHERE transaction_date <= w_ason_date
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               past_month_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) past_month_debit_sum,
                            sum (b.total_credit_sum) past_month_credit_sum,
                            SUM (b.gl_balance) past_month_gl_balance
                       FROM finance_ledger_balmon_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balmon_hist
                                WHERE transaction_date <= w_month_start_date - 1
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               this_month_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) this_month_debit_sum,
                            sum (b.total_credit_sum) this_month_credit_sum,
                            SUM (b.gl_balance) this_month_gl_balance
                       FROM finance_ledger_balance_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balance_hist
                                WHERE transaction_date <= w_month_end_date
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code),
               past_year_bal
               AS
                  (  SELECT b.gl_code,
                            sum (b.total_debit_sum) past_year_debit_sum,
                            sum (b.total_credit_sum) past_year_credit_sum,
                            SUM (b.gl_balance) past_year_gl_balance
                       FROM finance_ledger_balmon_hist b,
                            (  SELECT branch_code,
                                      gl_code,
                                      max (transaction_date) transaction_date
                                 FROM finance_ledger_balmon_hist
                                WHERE transaction_date <= w_year_start - 1
                             GROUP BY branch_code, gl_code) h
                      WHERE     h.gl_code = b.gl_code
                            AND h.branch_code = b.branch_code
                            AND h.transaction_date = b.transaction_date
                   GROUP BY b.gl_code)
            SELECT p_branch_code,
                   COALESCE (p.gl_code,
                             b.gl_code,
                             m.gl_code,
                             y.gl_code)
                      gl_code,
                   COALESCE (ason_credit_sum, 0.00)
                      ason_credit_sum,
                   COALESCE (ason_debit_sum, 0.00)
                      ason_debit_sum,
                   COALESCE (ason_gl_balance, 0.00)
                      ason_gl_balance,
                   COALESCE (asof_credit_sum, 0.00)
                      asof_credit_sum,
                   COALESCE (asof_debit_sum, 0.00)
                      asof_debit_sum,
                   COALESCE (asof_gl_balance, 0.00)
                      asof_gl_balance,
                   COALESCE (this_month_credit_sum, 0.00)
                      this_month_credit_sum,
                   COALESCE (this_month_debit_sum, 0.00)
                      this_month_debit_sum,
                   COALESCE (this_month_gl_balance, 0.00)
                      this_month_gl_balance,
                   COALESCE (past_month_credit_sum, 0.00)
                      past_month_credit_sum,
                   COALESCE (past_month_debit_sum, 0.00)
                      past_month_debit_sum,
                   COALESCE (past_month_gl_balance, 0.00)
                      past_month_gl_balance,
                   0.00
                      this_quarter_credit_sum,
                   0.00
                      this_quarter_debit_sum,
                   0.00
                      this_quarter_gl_balance,
                   0.00
                      past_quarter_credit_sum,
                   0.00
                      past_quarter_debit_sum,
                   0.00
                      past_quarter_gl_balance,
                   0.00
                      this_halfyear_credit_sum,
                   0.00
                      this_halfyear_debit_sum,
                   0.00
                      this_halfyear_gl_balance,
                   0.00
                      past_halfyear_credit_sum,
                   0.00
                      past_halfyear_debit_sum,
                   0.00
                      past_halfyear_gl_balance,
                   0.00
                      this_year_credit_sum,
                   0.00
                      this_year_debit_sum,
                   0.00
                      this_year_gl_balance,
                   COALESCE (past_year_credit_sum, 0.00)
                      past_year_credit_sum,
                   COALESCE (past_year_debit_sum, 0.00)
                      past_year_debit_sum,
                   COALESCE (past_year_gl_balance, 0.00)
                      past_year_gl_balance,
                   0.00
                      this_period_credit_sum,
                   0.00
                      this_period_debit_sum,
                   0.00
                      this_period_gl_balance,
                   p_app_user_id
                      app_user_id
              FROM (SELECT *
                      FROM finance_ledger_report_param
                     WHERE app_user_id = p_app_user_id) p
                   FULL OUTER JOIN asof_day_bal o ON (p.gl_code = o.gl_code)
                   FULL OUTER JOIN past_month_bal m
                      ON (p.gl_code = m.gl_code)
                   FULL OUTER JOIN past_year_bal y ON (p.gl_code = y.gl_code)
                   FULL OUTER JOIN this_month_bal t
                      ON (p.gl_code = t.gl_code)
                   FULL OUTER JOIN ason_day_bal b ON (p.gl_code = b.gl_code);
      END;
   END IF;

   --- Updating Parent Ledger Balance

   BEGIN
      FOR rec_parent_ledger IN (  SELECT DISTINCT gl_level, parent_code
                                    FROM finance_ledger_report_param
                                   WHERE app_user_id = p_app_user_id
                                ORDER BY gl_level DESC)
      LOOP
         FOR rec_parent_ledger_balance
            IN (SELECT sum (ason_credit_sum)
                          ason_credit_sum,
                       sum (ason_debit_sum)
                          ason_debit_sum,
                       sum (ason_gl_balance)
                          ason_gl_balance,
                       sum (asof_credit_sum)
                          asof_credit_sum,
                       sum (asof_debit_sum)
                          asof_debit_sum,
                       sum (asof_gl_balance)
                          asof_gl_balance,
                       sum (this_month_credit_sum)
                          this_month_credit_sum,
                       sum (this_month_debit_sum)
                          this_month_debit_sum,
                       sum (this_month_gl_balance)
                          this_month_gl_balance,
                       sum (past_month_credit_sum)
                          past_month_credit_sum,
                       sum (past_month_debit_sum)
                          past_month_debit_sum,
                       sum (past_month_gl_balance)
                          past_month_gl_balance,
                       sum (this_quarter_credit_sum)
                          this_quarter_credit_sum,
                       sum (this_quarter_debit_sum)
                          this_quarter_debit_sum,
                       sum (this_quarter_gl_balance)
                          this_quarter_gl_balance,
                       sum (past_quarter_credit_sum)
                          past_quarter_credit_sum,
                       sum (past_quarter_debit_sum)
                          past_quarter_debit_sum,
                       sum (past_quarter_gl_balance)
                          past_quarter_gl_balance,
                       sum (this_halfyear_credit_sum)
                          this_halfyear_credit_sum,
                       sum (this_halfyear_debit_sum)
                          this_halfyear_debit_sum,
                       sum (this_halfyear_gl_balance)
                          this_halfyear_gl_balance,
                       sum (past_halfyear_credit_sum)
                          past_halfyear_credit_sum,
                       sum (past_halfyear_debit_sum)
                          past_halfyear_debit_sum,
                       sum (past_halfyear_gl_balance)
                          past_halfyear_gl_balance,
                       sum (this_year_credit_sum)
                          this_year_credit_sum,
                       sum (this_year_debit_sum)
                          this_year_debit_sum,
                       sum (this_year_gl_balance)
                          this_year_gl_balance,
                       sum (past_year_credit_sum)
                          past_year_credit_sum,
                       sum (past_year_debit_sum)
                          past_year_debit_sum,
                       sum (past_year_gl_balance)
                          past_year_gl_balance,
                       sum (this_period_credit_sum)
                          this_period_credit_sum,
                       sum (this_period_debit_sum)
                          this_period_debit_sum,
                       sum (this_period_gl_balance)
                          this_period_gl_balance
                  FROM finance_ledger_report_balance b,
                       (SELECT *
                          FROM finance_ledger_report_param
                         WHERE app_user_id = p_app_user_id) p
                 WHERE     b.gl_code = p.gl_code
                       AND p.parent_code = rec_parent_ledger.parent_code
                       AND p.app_user_id = b.app_user_id
                       AND p.app_user_id = p_app_user_id)
         LOOP
            UPDATE finance_ledger_report_balance
               SET ason_gl_balance =
                      rec_parent_ledger_balance.ason_gl_balance,
                   ason_debit_sum = rec_parent_ledger_balance.ason_debit_sum,
                   ason_credit_sum =
                      rec_parent_ledger_balance.ason_credit_sum,
                   asof_debit_sum = rec_parent_ledger_balance.asof_debit_sum,
                   asof_credit_sum =
                      rec_parent_ledger_balance.asof_credit_sum,
                   asof_gl_balance =
                      rec_parent_ledger_balance.asof_gl_balance,
                   this_month_debit_sum =
                      rec_parent_ledger_balance.this_month_debit_sum,
                   this_month_credit_sum =
                      rec_parent_ledger_balance.this_month_credit_sum,
                   this_month_gl_balance =
                      rec_parent_ledger_balance.this_month_gl_balance,
                   past_month_debit_sum =
                      rec_parent_ledger_balance.past_month_debit_sum,
                   past_month_credit_sum =
                      rec_parent_ledger_balance.past_month_credit_sum,
                   past_month_gl_balance =
                      rec_parent_ledger_balance.past_month_gl_balance,
                   this_quarter_credit_sum =
                      rec_parent_ledger_balance.this_quarter_credit_sum,
                   this_quarter_debit_sum =
                      rec_parent_ledger_balance.this_quarter_debit_sum,
                   this_quarter_gl_balance =
                      rec_parent_ledger_balance.this_quarter_gl_balance,
                   past_quarter_credit_sum =
                      rec_parent_ledger_balance.past_quarter_credit_sum,
                   past_quarter_debit_sum =
                      rec_parent_ledger_balance.past_quarter_debit_sum,
                   past_quarter_gl_balance =
                      rec_parent_ledger_balance.past_quarter_gl_balance,
                   this_halfyear_credit_sum =
                      rec_parent_ledger_balance.this_halfyear_credit_sum,
                   this_halfyear_debit_sum =
                      rec_parent_ledger_balance.this_halfyear_debit_sum,
                   this_halfyear_gl_balance =
                      rec_parent_ledger_balance.this_halfyear_gl_balance,
                   past_halfyear_credit_sum =
                      rec_parent_ledger_balance.past_halfyear_credit_sum,
                   past_halfyear_debit_sum =
                      rec_parent_ledger_balance.past_halfyear_debit_sum,
                   past_halfyear_gl_balance =
                      rec_parent_ledger_balance.past_halfyear_gl_balance,
                   this_year_credit_sum =
                      rec_parent_ledger_balance.this_year_credit_sum,
                   this_year_debit_sum =
                      rec_parent_ledger_balance.this_year_debit_sum,
                   this_year_gl_balance =
                      rec_parent_ledger_balance.this_year_gl_balance,
                   past_year_credit_sum =
                      rec_parent_ledger_balance.past_year_credit_sum,
                   past_year_debit_sum =
                      rec_parent_ledger_balance.past_year_debit_sum,
                   past_year_gl_balance =
                      rec_parent_ledger_balance.past_year_gl_balance,
                   this_period_credit_sum =
                      rec_parent_ledger_balance.this_period_credit_sum,
                   this_period_debit_sum =
                      rec_parent_ledger_balance.this_period_debit_sum,
                   this_period_gl_balance =
                      rec_parent_ledger_balance.this_period_gl_balance
             WHERE     gl_code = rec_parent_ledger.parent_code
                   AND app_user_id = p_app_user_id;
         END LOOP;
      END LOOP;

      -- RAISE EXCEPTION USING MESSAGE = w_income_main_gl||w_expenses_main_gl;
      IF p_report_name = 'finance_asset_liabilities'
      THEN
         BEGIN
            FOR rec_parent_ledger_balance
               IN (WITH
                      income_balance
                      AS
                         (SELECT *
                           FROM finance_ledger_report_balance
                          WHERE     app_user_id = p_app_user_id
                                AND gl_code = w_income_main_gl),
                      expences_balance
                      AS
                         (SELECT *
                           FROM finance_ledger_report_balance
                          WHERE     app_user_id = p_app_user_id
                                AND gl_code = w_expenses_main_gl)
                   SELECT (i.ason_credit_sum + e.ason_credit_sum)
                             ason_credit_sum,
                          (i.ason_debit_sum + e.ason_debit_sum)
                             ason_debit_sum,
                          (i.ason_gl_balance + e.ason_gl_balance)
                             ason_gl_balance,
                          (i.asof_credit_sum + e.asof_credit_sum)
                             asof_credit_sum,
                          (i.asof_debit_sum + e.asof_debit_sum)
                             asof_debit_sum,
                          (i.asof_gl_balance + e.asof_gl_balance)
                             asof_gl_balance,
                          (i.this_month_credit_sum + e.this_month_credit_sum)
                             this_month_credit_sum,
                          (i.this_month_debit_sum + e.this_month_debit_sum)
                             this_month_debit_sum,
                          (i.this_month_gl_balance + e.this_month_gl_balance)
                             this_month_gl_balance,
                          (i.past_month_credit_sum + e.past_month_credit_sum)
                             past_month_credit_sum,
                          (i.past_month_debit_sum + e.past_month_debit_sum)
                             past_month_debit_sum,
                          (i.past_month_gl_balance + e.past_month_gl_balance)
                             past_month_gl_balance,
                          (  i.this_quarter_credit_sum
                           + e.this_quarter_credit_sum)
                             this_quarter_credit_sum,
                          (  i.this_quarter_debit_sum
                           + e.this_quarter_debit_sum)
                             this_quarter_debit_sum,
                          (  i.this_quarter_gl_balance
                           + e.this_quarter_gl_balance)
                             this_quarter_gl_balance,
                          (  i.past_quarter_credit_sum
                           + e.past_quarter_credit_sum)
                             past_quarter_credit_sum,
                          (  i.past_quarter_debit_sum
                           + e.past_quarter_debit_sum)
                             past_quarter_debit_sum,
                          (  i.past_quarter_gl_balance
                           + e.past_quarter_gl_balance)
                             past_quarter_gl_balance,
                          (  i.this_halfyear_credit_sum
                           + e.this_halfyear_credit_sum)
                             this_halfyear_credit_sum,
                          (  i.this_halfyear_debit_sum
                           + e.this_halfyear_debit_sum)
                             this_halfyear_debit_sum,
                          (  i.this_halfyear_gl_balance
                           + e.this_halfyear_gl_balance)
                             this_halfyear_gl_balance,
                          (  i.past_halfyear_credit_sum
                           + e.past_halfyear_credit_sum)
                             past_halfyear_credit_sum,
                          (  i.past_halfyear_debit_sum
                           + e.past_halfyear_debit_sum)
                             past_halfyear_debit_sum,
                          (  i.past_halfyear_gl_balance
                           + e.past_halfyear_gl_balance)
                             past_halfyear_gl_balance,
                          (i.this_year_credit_sum + e.this_year_credit_sum)
                             this_year_credit_sum,
                          (i.this_year_debit_sum + e.this_year_debit_sum)
                             this_year_debit_sum,
                          (i.this_year_gl_balance + e.this_year_gl_balance)
                             this_year_gl_balance,
                          (i.past_year_credit_sum + e.past_year_credit_sum)
                             past_year_credit_sum,
                          (i.past_year_debit_sum + e.past_year_debit_sum)
                             past_year_debit_sum,
                          (i.past_year_gl_balance + e.past_year_gl_balance)
                             past_year_gl_balance,
                          (  i.this_period_credit_sum
                           + e.this_period_credit_sum)
                             this_period_credit_sum,
                          (i.this_period_debit_sum + e.this_period_debit_sum)
                             this_period_debit_sum,
                          (  i.this_period_gl_balance
                           + e.this_period_gl_balance)
                             this_period_gl_balance
                     FROM income_balance i, expences_balance e)
            LOOP
               UPDATE finance_ledger_report_balance
                  SET ason_gl_balance =
                         rec_parent_ledger_balance.ason_gl_balance,
                      ason_debit_sum =
                         rec_parent_ledger_balance.ason_debit_sum,
                      ason_credit_sum =
                         rec_parent_ledger_balance.ason_credit_sum,
                      asof_debit_sum =
                         rec_parent_ledger_balance.asof_debit_sum,
                      asof_credit_sum =
                         rec_parent_ledger_balance.asof_credit_sum,
                      asof_gl_balance =
                         rec_parent_ledger_balance.asof_gl_balance,
                      this_month_debit_sum =
                         rec_parent_ledger_balance.this_month_debit_sum,
                      this_month_credit_sum =
                         rec_parent_ledger_balance.this_month_credit_sum,
                      this_month_gl_balance =
                         rec_parent_ledger_balance.this_month_gl_balance,
                      past_month_debit_sum =
                         rec_parent_ledger_balance.past_month_debit_sum,
                      past_month_credit_sum =
                         rec_parent_ledger_balance.past_month_credit_sum,
                      past_month_gl_balance =
                         rec_parent_ledger_balance.past_month_gl_balance,
                      this_quarter_credit_sum =
                         rec_parent_ledger_balance.this_quarter_credit_sum,
                      this_quarter_debit_sum =
                         rec_parent_ledger_balance.this_quarter_debit_sum,
                      this_quarter_gl_balance =
                         rec_parent_ledger_balance.this_quarter_gl_balance,
                      past_quarter_credit_sum =
                         rec_parent_ledger_balance.past_quarter_credit_sum,
                      past_quarter_debit_sum =
                         rec_parent_ledger_balance.past_quarter_debit_sum,
                      past_quarter_gl_balance =
                         rec_parent_ledger_balance.past_quarter_gl_balance,
                      this_halfyear_credit_sum =
                         rec_parent_ledger_balance.this_halfyear_credit_sum,
                      this_halfyear_debit_sum =
                         rec_parent_ledger_balance.this_halfyear_debit_sum,
                      this_halfyear_gl_balance =
                         rec_parent_ledger_balance.this_halfyear_gl_balance,
                      past_halfyear_credit_sum =
                         rec_parent_ledger_balance.past_halfyear_credit_sum,
                      past_halfyear_debit_sum =
                         rec_parent_ledger_balance.past_halfyear_debit_sum,
                      past_halfyear_gl_balance =
                         rec_parent_ledger_balance.past_halfyear_gl_balance,
                      this_year_credit_sum =
                         rec_parent_ledger_balance.this_year_credit_sum,
                      this_year_debit_sum =
                         rec_parent_ledger_balance.this_year_debit_sum,
                      this_year_gl_balance =
                         rec_parent_ledger_balance.this_year_gl_balance,
                      past_year_credit_sum =
                         rec_parent_ledger_balance.past_year_credit_sum,
                      past_year_debit_sum =
                         rec_parent_ledger_balance.past_year_debit_sum,
                      past_year_gl_balance =
                         rec_parent_ledger_balance.past_year_gl_balance,
                      this_period_credit_sum =
                         rec_parent_ledger_balance.this_period_credit_sum,
                      this_period_debit_sum =
                         rec_parent_ledger_balance.this_period_debit_sum,
                      this_period_gl_balance =
                         rec_parent_ledger_balance.this_period_gl_balance
                WHERE     gl_code = w_profit_and_loss_ledger
                      AND app_user_id = p_app_user_id;
            END LOOP;
         END;
      END IF;

      --- Updating Parent Ledger agin for profit loss balance effect

      BEGIN
         FOR rec_parent_ledger IN (  SELECT DISTINCT gl_level, parent_code
                                       FROM finance_ledger_report_param
                                      WHERE app_user_id = p_app_user_id
                                   ORDER BY gl_level DESC)
         LOOP
            FOR rec_parent_ledger_balance
               IN (SELECT sum (ason_credit_sum)
                             ason_credit_sum,
                          sum (ason_debit_sum)
                             ason_debit_sum,
                          sum (ason_gl_balance)
                             ason_gl_balance,
                          sum (asof_credit_sum)
                             asof_credit_sum,
                          sum (asof_debit_sum)
                             asof_debit_sum,
                          sum (asof_gl_balance)
                             asof_gl_balance,
                          sum (this_month_credit_sum)
                             this_month_credit_sum,
                          sum (this_month_debit_sum)
                             this_month_debit_sum,
                          sum (this_month_gl_balance)
                             this_month_gl_balance,
                          sum (past_month_credit_sum)
                             past_month_credit_sum,
                          sum (past_month_debit_sum)
                             past_month_debit_sum,
                          sum (past_month_gl_balance)
                             past_month_gl_balance,
                          sum (this_quarter_credit_sum)
                             this_quarter_credit_sum,
                          sum (this_quarter_debit_sum)
                             this_quarter_debit_sum,
                          sum (this_quarter_gl_balance)
                             this_quarter_gl_balance,
                          sum (past_quarter_credit_sum)
                             past_quarter_credit_sum,
                          sum (past_quarter_debit_sum)
                             past_quarter_debit_sum,
                          sum (past_quarter_gl_balance)
                             past_quarter_gl_balance,
                          sum (this_halfyear_credit_sum)
                             this_halfyear_credit_sum,
                          sum (this_halfyear_debit_sum)
                             this_halfyear_debit_sum,
                          sum (this_halfyear_gl_balance)
                             this_halfyear_gl_balance,
                          sum (past_halfyear_credit_sum)
                             past_halfyear_credit_sum,
                          sum (past_halfyear_debit_sum)
                             past_halfyear_debit_sum,
                          sum (past_halfyear_gl_balance)
                             past_halfyear_gl_balance,
                          sum (this_year_credit_sum)
                             this_year_credit_sum,
                          sum (this_year_debit_sum)
                             this_year_debit_sum,
                          sum (this_year_gl_balance)
                             this_year_gl_balance,
                          sum (past_year_credit_sum)
                             past_year_credit_sum,
                          sum (past_year_debit_sum)
                             past_year_debit_sum,
                          sum (past_year_gl_balance)
                             past_year_gl_balance,
                          sum (this_period_credit_sum)
                             this_period_credit_sum,
                          sum (this_period_debit_sum)
                             this_period_debit_sum,
                          sum (this_period_gl_balance)
                             this_period_gl_balance
                     FROM finance_ledger_report_balance b,
                          (SELECT *
                             FROM finance_ledger_report_param
                            WHERE app_user_id = p_app_user_id) p
                    WHERE     b.gl_code = p.gl_code
                          AND p.parent_code = rec_parent_ledger.parent_code
                          AND p.app_user_id = b.app_user_id
                          AND p.app_user_id = p_app_user_id)
            LOOP
               UPDATE finance_ledger_report_balance
                  SET ason_gl_balance =
                         rec_parent_ledger_balance.ason_gl_balance,
                      ason_debit_sum =
                         rec_parent_ledger_balance.ason_debit_sum,
                      ason_credit_sum =
                         rec_parent_ledger_balance.ason_credit_sum,
                      asof_debit_sum =
                         rec_parent_ledger_balance.asof_debit_sum,
                      asof_credit_sum =
                         rec_parent_ledger_balance.asof_credit_sum,
                      asof_gl_balance =
                         rec_parent_ledger_balance.asof_gl_balance,
                      this_month_debit_sum =
                         rec_parent_ledger_balance.this_month_debit_sum,
                      this_month_credit_sum =
                         rec_parent_ledger_balance.this_month_credit_sum,
                      this_month_gl_balance =
                         rec_parent_ledger_balance.this_month_gl_balance,
                      past_month_debit_sum =
                         rec_parent_ledger_balance.past_month_debit_sum,
                      past_month_credit_sum =
                         rec_parent_ledger_balance.past_month_credit_sum,
                      past_month_gl_balance =
                         rec_parent_ledger_balance.past_month_gl_balance,
                      this_quarter_credit_sum =
                         rec_parent_ledger_balance.this_quarter_credit_sum,
                      this_quarter_debit_sum =
                         rec_parent_ledger_balance.this_quarter_debit_sum,
                      this_quarter_gl_balance =
                         rec_parent_ledger_balance.this_quarter_gl_balance,
                      past_quarter_credit_sum =
                         rec_parent_ledger_balance.past_quarter_credit_sum,
                      past_quarter_debit_sum =
                         rec_parent_ledger_balance.past_quarter_debit_sum,
                      past_quarter_gl_balance =
                         rec_parent_ledger_balance.past_quarter_gl_balance,
                      this_halfyear_credit_sum =
                         rec_parent_ledger_balance.this_halfyear_credit_sum,
                      this_halfyear_debit_sum =
                         rec_parent_ledger_balance.this_halfyear_debit_sum,
                      this_halfyear_gl_balance =
                         rec_parent_ledger_balance.this_halfyear_gl_balance,
                      past_halfyear_credit_sum =
                         rec_parent_ledger_balance.past_halfyear_credit_sum,
                      past_halfyear_debit_sum =
                         rec_parent_ledger_balance.past_halfyear_debit_sum,
                      past_halfyear_gl_balance =
                         rec_parent_ledger_balance.past_halfyear_gl_balance,
                      this_year_credit_sum =
                         rec_parent_ledger_balance.this_year_credit_sum,
                      this_year_debit_sum =
                         rec_parent_ledger_balance.this_year_debit_sum,
                      this_year_gl_balance =
                         rec_parent_ledger_balance.this_year_gl_balance,
                      past_year_credit_sum =
                         rec_parent_ledger_balance.past_year_credit_sum,
                      past_year_debit_sum =
                         rec_parent_ledger_balance.past_year_debit_sum,
                      past_year_gl_balance =
                         rec_parent_ledger_balance.past_year_gl_balance,
                      this_period_credit_sum =
                         rec_parent_ledger_balance.this_period_credit_sum,
                      this_period_debit_sum =
                         rec_parent_ledger_balance.this_period_debit_sum,
                      this_period_gl_balance =
                         rec_parent_ledger_balance.this_period_gl_balance
                WHERE     gl_code = rec_parent_ledger.parent_code
                      AND app_user_id = p_app_user_id;
            END LOOP;
         END LOOP;
      END;


      IF p_report_name = 'finance_receipt_payment'
      THEN
         FOR rec_cashnbank_list IN (SELECT gl_code
                                      FROM finance_cash_and_bank_ledger
                                     WHERE is_active)
         LOOP
            SELECT o_gl_balance
            INTO w_asonday_opening_bal
            FROM fn_finance_get_ason_glbal (p_branch_code,
                                            rec_cashnbank_list.gl_code,
                                            w_ason_date - 1);

            SELECT o_gl_balance
            INTO w_month_opening_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (date_trunc ('month', w_ason_date) AS DATE) - 1);

            SELECT o_gl_balance
            INTO w_year_opening_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (date_trunc ('year', w_ason_date) AS DATE) - 1);


            SELECT o_gl_balance
            INTO w_asonday_closing_bal
            FROM fn_finance_get_ason_glbal (p_branch_code,
                                            rec_cashnbank_list.gl_code,
                                            w_ason_date);

            SELECT o_gl_balance
            INTO w_month_closing_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (
                         date_trunc ('month', w_ason_date)
                       + INTERVAL '1 months'
                       - INTERVAL '1 day'
                          AS DATE));

            SELECT o_gl_balance
            INTO w_year_closing_bal
            FROM fn_finance_get_ason_glbal (
                    p_branch_code,
                    rec_cashnbank_list.gl_code,
                    CAST (
                         date_trunc ('year', w_ason_date)
                       + INTERVAL '12 months'
                       - INTERVAL '1 day'
                          AS DATE));

            UPDATE finance_ledger_report_balance
               SET ason_credit_sum = w_asonday_opening_bal,
                   asof_credit_sum = NULL,
                   this_month_credit_sum = w_month_opening_bal,
                   this_year_credit_sum = w_year_opening_bal,
                   ason_debit_sum = w_asonday_closing_bal,
                   asof_debit_sum = NULL,
                   this_month_debit_sum = w_month_closing_bal,
                   this_year_debit_sum = w_year_closing_bal
             WHERE     gl_code = rec_cashnbank_list.gl_code
                   AND app_user_id = p_app_user_id;
         END LOOP;
      END IF;


      FOR rec_parent_ledger_balance
         IN (SELECT *
              FROM finance_ledger_report_balance
             WHERE     app_user_id = p_app_user_id
                   AND gl_code <> w_profit_and_loss_ledger)
      LOOP
         UPDATE finance_ledger_report_balance
            SET ason_gl_balance =
                   abs (rec_parent_ledger_balance.ason_gl_balance),
                ason_debit_sum =
                   abs (rec_parent_ledger_balance.ason_debit_sum),
                ason_credit_sum =
                   abs (rec_parent_ledger_balance.ason_credit_sum),
                asof_debit_sum =
                   abs (rec_parent_ledger_balance.asof_debit_sum),
                asof_credit_sum =
                   abs (rec_parent_ledger_balance.asof_credit_sum),
                asof_gl_balance =
                   abs (rec_parent_ledger_balance.asof_gl_balance),
                this_month_debit_sum =
                   abs (rec_parent_ledger_balance.this_month_debit_sum),
                this_month_credit_sum =
                   abs (rec_parent_ledger_balance.this_month_credit_sum),
                this_month_gl_balance =
                   abs (rec_parent_ledger_balance.this_month_gl_balance),
                past_month_debit_sum =
                   abs (rec_parent_ledger_balance.past_month_debit_sum),
                past_month_credit_sum =
                   abs (rec_parent_ledger_balance.past_month_credit_sum),
                past_month_gl_balance =
                   abs (rec_parent_ledger_balance.past_month_gl_balance),
                this_quarter_credit_sum =
                   abs (rec_parent_ledger_balance.this_quarter_credit_sum),
                this_quarter_debit_sum =
                   abs (rec_parent_ledger_balance.this_quarter_debit_sum),
                this_quarter_gl_balance =
                   abs (rec_parent_ledger_balance.this_quarter_gl_balance),
                past_quarter_credit_sum =
                   abs (rec_parent_ledger_balance.past_quarter_credit_sum),
                past_quarter_debit_sum =
                   abs (rec_parent_ledger_balance.past_quarter_debit_sum),
                past_quarter_gl_balance =
                   abs (rec_parent_ledger_balance.past_quarter_gl_balance),
                this_halfyear_credit_sum =
                   abs (rec_parent_ledger_balance.this_halfyear_credit_sum),
                this_halfyear_debit_sum =
                   abs (rec_parent_ledger_balance.this_halfyear_debit_sum),
                this_halfyear_gl_balance =
                   abs (rec_parent_ledger_balance.this_halfyear_gl_balance),
                past_halfyear_credit_sum =
                   abs (rec_parent_ledger_balance.past_halfyear_credit_sum),
                past_halfyear_debit_sum =
                   abs (rec_parent_ledger_balance.past_halfyear_debit_sum),
                past_halfyear_gl_balance =
                   abs (rec_parent_ledger_balance.past_halfyear_gl_balance),
                this_year_credit_sum =
                   abs (rec_parent_ledger_balance.this_year_credit_sum),
                this_year_debit_sum =
                   abs (rec_parent_ledger_balance.this_year_debit_sum),
                this_year_gl_balance =
                   abs (rec_parent_ledger_balance.this_year_gl_balance),
                past_year_credit_sum =
                   abs (rec_parent_ledger_balance.past_year_credit_sum),
                past_year_debit_sum =
                   abs (rec_parent_ledger_balance.past_year_debit_sum),
                past_year_gl_balance =
                   abs (rec_parent_ledger_balance.past_year_gl_balance),
                this_period_credit_sum =
                   abs (rec_parent_ledger_balance.this_period_credit_sum),
                this_period_debit_sum =
                   abs (rec_parent_ledger_balance.this_period_debit_sum),
                this_period_gl_balance =
                   abs (rec_parent_ledger_balance.this_period_gl_balance)
          WHERE     gl_code = rec_parent_ledger_balance.gl_code
                AND app_user_id = p_app_user_id;
      END LOOP;
   END;


   IF p_report_name = 'finance_receipt_payment'
   THEN
      SELECT *
        INTO w_status, w_errm
        FROM fn_run_finance_ledger_receipt_payment (p_app_user_id);
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_run_finance_ledger_receipt_payment
CREATE OR REPLACE FUNCTION fn_run_finance_ledger_receipt_payment(p_app_user_id character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status    VARCHAR;
   w_errm      VARCHAR;
   w_counter   INTEGER;
BEGIN
   DELETE FROM appauth_report_table_tabular
         WHERE app_user_id = P_app_user_id;

   INSERT INTO appauth_report_table_tabular (report_column1,
                                             report_column2,
                                             report_column3,
                                             report_column4,
                                             report_column5,
                                             report_column6,
                                             report_column7,
                                             report_column8,
                                             report_column9,
                                             app_user_id)
      SELECT 1
                receipt_serial_number,
             'OPENING'
                receipt_gl_name,
             'padding-left: 10px; font-weight: bold;;'
                receipt_gl_level_class,
             NULL
                ason_credit_sum,
             NULL
                asof_credit_sum,
             NULL
                this_month_credit_sum,
             NULL
                this_year_credit_sum,
             'O'
                receipt_payment_type,
             FALSE
                is_leaf_node,
             p_app_user_id
                app_user_id;

   INSERT INTO appauth_report_table_tabular (report_column1,
                                             report_column2,
                                             report_column3,
                                             report_column4,
                                             report_column5,
                                             report_column6,
                                             report_column7,
                                             report_column8,
                                             report_column9,
                                             app_user_id)
      SELECT *
      FROM (  SELECT row_number () OVER (ORDER BY p.gl_code) + 1
                        receipt_serial_number,
                     p.gl_name
                        receipt_gl_name,
                     p.gl_level_class
                        receipt_gl_level_class,
                     ason_credit_sum,
                     asof_credit_sum,
                     this_month_credit_sum,
                     this_year_credit_sum,
                     'O'
                        receipt_payment_type,
                     FALSE
                        is_leaf_node,
                     p_app_user_id
                        app_user_id
                FROM finance_ledger_report_balance b,
                     finance_ledger_report_param p
               WHERE     b.gl_code = p.gl_code
                     AND b.app_user_id = p.app_user_id
                     AND p.app_user_id = p_app_user_id
                     AND asof_credit_sum IS NULL
            ORDER BY p.gl_code) T;

   SELECT COUNT (app_user_id)
     INTO w_counter
     FROM appauth_report_table_tabular
    WHERE app_user_id = P_app_user_id AND report_column8 IN ('O');

   INSERT INTO appauth_report_table_tabular (report_column1,
                                             report_column2,
                                             report_column3,
                                             report_column4,
                                             report_column5,
                                             report_column6,
                                             report_column7,
                                             report_column8,
                                             report_column9,
                                             app_user_id)
        SELECT row_number () OVER (ORDER BY p.gl_code) + w_counter
                  receipt_serial_number,
               p.gl_name
                  receipt_gl_name,
               p.gl_level_class
                  receipt_gl_level_class,
               ason_credit_sum,
               asof_credit_sum,
               this_month_credit_sum,
               this_year_credit_sum,
               'R'
                  receipt_payment_type,
               is_leaf_node,
               p_app_user_id
                  app_user_id
          FROM finance_ledger_report_balance b, finance_ledger_report_param p
         WHERE     b.gl_code = p.gl_code
               AND b.app_user_id = p.app_user_id
               AND p.app_user_id = p_app_user_id
               AND (   ason_credit_sum > 0
                    OR asof_credit_sum > 0
                    OR this_month_credit_sum > 0
                    OR this_year_credit_sum > 0)
               AND asof_credit_sum IS NOT NULL
      ORDER BY p.gl_code;

   INSERT INTO appauth_report_table_tabular (report_column1,
                                             report_column2,
                                             report_column3,
                                             report_column4,
                                             report_column5,
                                             report_column6,
                                             report_column7,
                                             report_column8,
                                             report_column9,
                                             app_user_id)
        SELECT row_number () OVER (ORDER BY p.gl_code) payment_serial_number,
               p.gl_name payment_gl_name,
               p.gl_level_class payment_gl_level_class,
               ason_debit_sum,
               asof_debit_sum,
               this_month_debit_sum,
               this_year_debit_sum,
               'P' receipt_payment_type,
               is_leaf_node,
               p_app_user_id app_user_id
          FROM finance_ledger_report_balance b, finance_ledger_report_param p
         WHERE     b.gl_code = p.gl_code
               AND b.app_user_id = p.app_user_id
               AND p.app_user_id = p_app_user_id
               AND (   ason_debit_sum > 0
                    OR asof_debit_sum > 0
                    OR this_month_debit_sum > 0
                    OR this_year_debit_sum > 0)
               AND asof_debit_sum IS NOT NULL
      ORDER BY p.gl_code;

   SELECT COUNT (app_user_id) + 1
     INTO w_counter
     FROM appauth_report_table_tabular
    WHERE app_user_id = P_app_user_id AND report_column8 = 'P';

   INSERT INTO appauth_report_table_tabular (report_column1,
                                             report_column2,
                                             report_column3,
                                             report_column4,
                                             report_column5,
                                             report_column6,
                                             report_column7,
                                             report_column8,
                                             report_column9,
                                             app_user_id)
      SELECT w_counter
                receipt_serial_number,
             'CLOSING'
                receipt_gl_name,
             'padding-left: 10px; font-weight: bold;;'
                receipt_gl_level_class,
             NULL
                ason_credit_sum,
             NULL
                asof_credit_sum,
             NULL
                this_month_credit_sum,
             NULL
                this_year_credit_sum,
             'C'
                receipt_payment_type,
             FALSE
                is_leaf_node,
             p_app_user_id
                app_user_id;

   INSERT INTO appauth_report_table_tabular (report_column1,
                                             report_column2,
                                             report_column3,
                                             report_column4,
                                             report_column5,
                                             report_column6,
                                             report_column7,
                                             report_column8,
                                             report_column9,
                                             app_user_id)
      SELECT *
      FROM (  SELECT row_number () OVER (ORDER BY p.gl_code) + w_counter
                        payment_serial_number,
                     p.gl_name
                        payment_gl_name,
                     p.gl_level_class
                        payment_gl_level_class,
                     ason_debit_sum,
                     asof_debit_sum,
                     this_month_debit_sum,
                     this_year_debit_sum,
                     'C'
                        receipt_payment_type,
                     FALSE
                        is_leaf_node,
                     p_app_user_id
                        app_user_id
                FROM finance_ledger_report_balance b,
                     finance_ledger_report_param p
               WHERE     b.gl_code = p.gl_code
                     AND b.app_user_id = p.app_user_id
                     AND p.app_user_id = p_app_user_id
                     AND asof_debit_sum IS NULL
            ORDER BY p.gl_code) t;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      IF w_status = 'E'
      THEN
         o_status := w_status;
         o_errm := w_errm;
      ELSE
         o_errm := SQLERRM;
         o_status := 'E';
      END IF;
END;
$$;

-- fn_run_report
CREATE OR REPLACE FUNCTION fn_run_report(p_app_user_id character, p_report_name character, OUT o_status character, OUT o_errm character) RETURNS record
    LANGUAGE plpgsql
    AS $$
DECLARE
   w_status                 VARCHAR;
   w_errm                   VARCHAR;
   w_sql_stat               TEXT := '';
   w_from_date              DATE;
   w_upto_date              DATE;
   w_ason_date              DATE;
   w_current_business_day   DATE;
   w_ledger_code            VARCHAR;
   w_invoice_number         VARCHAR;
   w_user_id                VARCHAR;
   w_acc_type_code          VARCHAR;
   w_employee_id            VARCHAR;
   w_client_id              VARCHAR;
   w_supplier_id            VARCHAR;
   w_account_number         VARCHAR;
   w_account_title          VARCHAR;
   w_product_id             VARCHAR;
   w_branch_code            INTEGER;
   w_zero_balance           VARCHAR := 'N';
   w_transfer_tran          VARCHAR := 'N';
   w_delar_id               INTEGER;
   w_closing_balance        NUMERIC (22, 2);
   w_opening_balance        NUMERIC (22, 2);
   w_cash_gl_code           VARCHAR;
   rec_delar_list           RECORD;
   rec_branch_list          RECORD;
   rec_product_list         RECORD;
   w_branch_name            VARCHAR;
   w_branch_address         VARCHAR;
   w_empty_sheet            VARCHAR;
   w_center_name            VARCHAR;
   w_center_address         VARCHAR;
BEGIN
   DELETE FROM appauth_report_table_tabular
         WHERE app_user_id = p_app_user_id;

   SELECT CASE WHEN parameter_values != '' THEN parameter_values END w_user_id
     INTO w_user_id
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_user_id'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   SELECT CASE
             WHEN parameter_values != ''
             THEN
                cast (parameter_values AS INTEGER)
          END w_branch_code
     INTO w_branch_code
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_branch_code'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   IF w_branch_code IS NOT NULL
   THEN
      SELECT branch_name, branch_address
        INTO w_branch_name, w_branch_address
        FROM appauth_branch
       WHERE branch_code = w_branch_code;

      BEGIN
         INSERT INTO appauth_report_parameter (app_user_id,
                                               report_name,
                                               parameter_name,
                                               parameter_values)
              VALUES (p_app_user_id,
                      p_report_name,
                      'p_branch_name',
                      w_branch_name);

         INSERT INTO appauth_report_parameter (app_user_id,
                                               report_name,
                                               parameter_name,
                                               parameter_values)
              VALUES (p_app_user_id,
                      p_report_name,
                      'p_branch_address',
                      w_branch_address);
      END;
   END IF;

   SELECT CASE
             WHEN parameter_values != '' THEN cast (parameter_values AS DATE)
          END p_from_date
     INTO w_from_date
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_from_date'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   SELECT CASE
             WHEN parameter_values != '' THEN cast (parameter_values AS DATE)
          END p_upto_date
     INTO w_upto_date
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_upto_date'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   SELECT CASE
             WHEN parameter_values != '' THEN cast (parameter_values AS DATE)
          END p_ason_date
     INTO w_ason_date
     FROM appauth_report_parameter
    WHERE     parameter_name = 'p_ason_date'
          AND report_name = p_report_name
          AND app_user_id = p_app_user_id;

   IF w_from_date = w_upto_date AND w_ason_date IS NULL
   THEN
      w_ason_date := w_upto_date;
   END IF;

   IF p_report_name = 'finance_cashnbank_report'
   THEN
      BEGIN
         SELECT cash_gl_code
           INTO w_cash_gl_code
           FROM finance_application_settings;

         SELECT CASE
                   WHEN parameter_values != ''
                   THEN
                      cast (parameter_values AS DATE)
                END p_ason_date
           INTO w_ason_date
           FROM appauth_report_parameter
          WHERE     parameter_name = 'p_ason_date'
                AND report_name = p_report_name
                AND app_user_id = p_app_user_id;

         FOR rec_branch_list
            IN (SELECT DISTINCT branch_code
                  FROM finance_ledger_balance
                 WHERE     last_balance_update <= w_ason_date
                       AND gl_code = w_cash_gl_code)
         LOOP
            SELECT *
            INTO w_status, w_status
            FROM fn_finance_glbal_hist (w_cash_gl_code,
                                        rec_delar_list.delar_id,
                                        w_ason_date);
         END LOOP;

         BEGIN
            SELECT o_gl_balance
            INTO w_opening_balance
            FROM fn_finance_get_ason_glbal (0,
                                            w_cash_gl_code,
                                            w_ason_date - 1);
         END;

         BEGIN
            SELECT o_gl_balance
              INTO w_closing_balance
              FROM fn_finance_get_ason_glbal (0, w_cash_gl_code, w_ason_date);
         END;

         INSERT INTO appauth_report_parameter (parameter_name,
                                               report_name,
                                               app_user_id,
                                               parameter_values)
              VALUES ('p_closing_balance',
                      p_report_name,
                      p_app_user_id,
                      w_closing_balance);

         INSERT INTO appauth_report_parameter (parameter_name,
                                               report_name,
                                               app_user_id,
                                               parameter_values)
              VALUES ('p_opening_balance',
                      p_report_name,
                      p_app_user_id,
                      w_opening_balance);
      END;

      SELECT
      INTO w_status, w_errm
      FROM fn_run_finance_cash_report (COALESCE (w_branch_code, 0),
                                       w_from_date,
                                       w_upto_date,
                                       p_app_user_id);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   ELSIF p_report_name IN ('finance_trial_balance',
                           'finance_receipt_payment',
                           'finance_asset_liabilities',
                           'finance_income_expenses')
   THEN
      IF COALESCE (w_branch_code, 0) > 0
      THEN
         SELECT *
         INTO w_status, w_errm
         FROM fn_run_finance_ledger_balance_branch (
                 COALESCE (w_branch_code, 0),
                 p_report_name,
                 w_ason_date,
                 w_from_date,
                 w_upto_date,
                 p_app_user_id);
      ELSE
         SELECT *
         INTO w_status, w_errm
         FROM fn_run_finance_ledger_balance_headoffice (
                 COALESCE (w_branch_code, 0),
                 p_report_name,
                 w_ason_date,
                 w_from_date,
                 w_upto_date,
                 p_app_user_id);
      END IF;

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   ELSIF p_report_name IN
            ('finance_account_balance_report',
             'finance_cash_transaction_details',
             'finance_ledger_statements')
   THEN
      SELECT *
        INTO w_status, w_errm
        FROM fn_run_finance_all_report (p_app_user_id, p_report_name);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   ELSIF p_report_name IN ('sales_inventory_balance',
                           'sales_purchasenreturnstmt_details',
                           'sales_purchasenreturn_details',
                           'daywise_purchase_list')
   THEN
      SELECT *
        INTO w_status, w_errm
        FROM fn_run_purchase_report (p_app_user_id, p_report_name);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   ELSIF p_report_name IN ('sales_invoice',
                           'sales_daywisesales',
                           'sales_and_return_details',
                           'sales_and_return_statement',
                           'sales_profit_and_loss',
                           'sales_details_report')
   THEN
      SELECT *
        INTO w_status, w_errm
        FROM fn_run_sales_report (p_app_user_id, p_report_name);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   ELSIF p_report_name = 'micfin_monthly_collection_sheet'
   THEN
      SELECT parameter_values
       INTO w_empty_sheet
       FROM appauth_report_parameter
      WHERE     parameter_name = 'p_empty_sheet'
            AND report_name = p_report_name
            AND app_user_id = p_app_user_id;

      SELECT *
        INTO w_status, w_errm
        FROM fn_run_micfin_collection_sheet (w_branch_code,
                                             w_center_code,
                                             w_ason_date,
                                             w_empty_sheet,
                                             p_app_user_id);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   ELSIF p_report_name IN
            ('sales_emicollect_report', 'micfin_collectiondetails_report')
   THEN
      SELECT *
        INTO w_status, w_errm
        FROM fn_run_sales_emi_report (p_app_user_id, p_report_name);

      IF w_status = 'E'
      THEN
         RAISE EXCEPTION USING MESSAGE = w_errm;
      END IF;
   END IF;

   o_status := 'S';
   o_errm := '';
EXCEPTION
   WHEN OTHERS
   THEN
      o_errm := SQLERRM;
      o_status := 'E';
END;
$$;
