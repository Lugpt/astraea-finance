CREATE TABLE IF NOT EXISTS ledger(id serial primary key,title text unique not null);
CREATE TABLE IF NOT EXISTS period(
 l int references ledger, p text, step int default 0 check(step between 0 and 15),
 closed boolean default false, reopen text, budget numeric(20,4) default 0 check(budget>=0),
 primary key(l,p));
CREATE TABLE IF NOT EXISTS store(
 l int references ledger,id text,title text not null,area text not null,opened date not null,
 primary key(l,id),unique(l,title));
CREATE TABLE IF NOT EXISTS account(l int references ledger,id text,title text not null,kind text not null,primary key(l,id));
CREATE TABLE IF NOT EXISTS contract(
 l int,p text,s text,partner text,rate numeric(6,2) check(rate between 0 and 100),floor_amt numeric(20,4) check(floor_amt>=0),
 threshold numeric(20,4) check(threshold>=0),extra numeric(6,2) check(extra>=0 and extra+rate<=100),
 primary key(l,p,s,partner), foreign key(l,p) references period,foreign key(l,s) references store);
CREATE TABLE IF NOT EXISTS voucher(
 id bigserial primary key,l int not null,p text not null,n int not null,dt date not null,
 s text not null,memo text not null,approval text,source text not null,rev bigint unique, maker text not null, reviewer text,poster text,
 status text check(status in ('草稿','待审核','待过账','已过账','已作废')) not null,
 fingerprint text,created timestamptz default now(),
 unique(l,p,n),unique(l,id),unique(l,approval),unique(l,fingerprint),
 foreign key(l,p) references period,foreign key(l,s) references store,foreign key(l,rev) references voucher(l,id),
 check(to_char(dt,'YYYY-MM')=p),check(source!='审批' or length(trim(coalesce(approval,'')))>0),
 check(maker<>reviewer and maker<>poster and reviewer<>poster),
 check(status not in ('待过账','已过账') or reviewer is not null),
 check(status!='已过账' or poster is not null));
CREATE TABLE IF NOT EXISTS entry(l int not null,v bigint not null,seq int,code text not null,
 amt numeric(20,4) not null check(amt<>0 and amt=round(amt,2)),dim jsonb default '{}',
 primary key(v,seq), foreign key(l,v) references voucher(l,id), foreign key(l,code) references account);
CREATE INDEX IF NOT EXISTS bystore on voucher(l,p,s,status);
CREATE INDEX IF NOT EXISTS byaccount on entry(l,code,v);
CREATE TABLE IF NOT EXISTS filedata(l int,v bigint primary key,filename text,digest text,body bytea, foreign key(l,v) references voucher(l,id));
CREATE TABLE IF NOT EXISTS audit(id bigserial primary key,l int references ledger,actor text,action text,detail text,ts text,prev text,digest text);
CREATE INDEX IF NOT EXISTS chain on audit(l,id desc);
CREATE TABLE IF NOT EXISTS batch(l int,p text,at_time timestamptz default now(),actor text,digest text,doc jsonb,primary key(l,p),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS receipt(l int,p text,s text,partner text,paid numeric(20,4) check(paid>=0),note text,actor text,updated timestamptz default now(),primary key(l,p,s,partner),foreign key(l,p) references batch, foreign key(l,p,s,partner) references contract);
CREATE TABLE IF NOT EXISTS sessions(token text primary key,actor text,touched timestamptz default now());
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS account text;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS sid text;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS ip text;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS ua text;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS created timestamptz default now();
CREATE TABLE IF NOT EXISTS inbox(l int,p text,category text,num text,title text,amt numeric(20,4) check(amt>0),deduction numeric(20,4) check(deduction>=0 and deduction<=amt),s text,primary key(l,category,num),foreign key(l,p) references period,foreign key(l,s) references store);
CREATE TABLE IF NOT EXISTS invoice(
 l int not null,id bigserial primary key,p text not null,
 direction text not null check(direction in ('销项','进项')),
 num text not null,code text not null default '',dt date not null,partner text not null,
 amount numeric(20,4) not null check(amount>0),
 tax_rate numeric(6,2) not null check(tax_rate>=0 and tax_rate<=100),
 tax numeric(20,4) not null check(tax>=0),total numeric(20,4) not null,
 memo text not null default '',status text not null default '正常' check(status in ('正常','作废')),
 voucher bigint,created timestamptz default now(),
 unique(l,direction,num),check(to_char(dt,'YYYY-MM')=p),check(total=amount+tax),
 foreign key(l,p) references period,foreign key(l,voucher) references voucher(l,id));
CREATE TABLE IF NOT EXISTS asset(
 l int not null,id bigserial primary key,code text not null,title text not null,
 category text not null,s text not null,acquired date not null,
 original numeric(20,4) not null check(original>0),
 salvage_rate numeric(6,2) not null default 5 check(salvage_rate>=0 and salvage_rate<100),
 life_months int not null check(life_months between 1 and 600),
 method text not null default '直线法',status text not null default '在用' check(status in ('在用','已处置')),
 disposed date,created timestamptz default now(),
 unique(l,id),unique(l,code),foreign key(l,s) references store(l,id));
CREATE TABLE IF NOT EXISTS depreciation(
 l int not null,asset bigint not null,p text not null,
 amount numeric(20,4) not null check(amount>0),voucher bigint,
 primary key(l,asset,p),foreign key(l,asset) references asset(l,id),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS payroll(
 l int not null,id bigserial primary key,p text not null,s text not null,employee text not null,
 gross numeric(20,4) not null check(gross>0),social numeric(20,4) not null default 0 check(social>=0),
 special numeric(20,4) not null default 0 check(special>=0),
 tax numeric(20,4) not null check(tax>=0),net numeric(20,4) not null check(net>=0),
 voucher bigint,created timestamptz default now(),
 unique(l,p,employee),check(net=gross-social-tax),
 foreign key(l,p) references period,foreign key(l,s) references store(l,id));
CREATE OR REPLACE FUNCTION immutable() RETURNS trigger language plpgsql AS $$
BEGIN RAISE EXCEPTION 'append only'; END $$;
DO $$ DECLARE t text; BEGIN
FOREACH t IN ARRAY ARRAY['entry','audit','batch','filedata','inbox','contract'] LOOP
EXECUTE format('CREATE OR REPLACE TRIGGER protect BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable()',t);
END LOOP; END $$;
CREATE OR REPLACE FUNCTION protect_v() RETURNS trigger language plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' OR (TG_OP='UPDATE' AND OLD.status in ('已过账','已作废')) THEN RAISE EXCEPTION 'sealed'; END IF;
 IF (select closed from period where l=new.l and p=new.p for update) THEN RAISE EXCEPTION 'closed'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER guard_v BEFORE INSERT OR UPDATE OR DELETE ON voucher FOR EACH ROW EXECUTE FUNCTION protect_v();
CREATE OR REPLACE FUNCTION check_sum() RETURNS trigger language plpgsql AS $$
BEGIN
 IF (select coalesce(sum(amt),1) from entry where v=new.id)<>0 THEN RAISE EXCEPTION 'unbalanced'; END IF;
 RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS balanced ON voucher;
CREATE CONSTRAINT TRIGGER balanced AFTER INSERT OR UPDATE ON voucher DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_sum();
CREATE OR REPLACE FUNCTION guard_line() RETURNS trigger language plpgsql AS $$
BEGIN
 IF NOT EXISTS (select 1 from voucher where id=new.v and xmin::text=pg_current_xact_id()::xid::text and (status in ('草稿','待审核') or maker='样例导入')) THEN RAISE EXCEPTION 'sealed lines'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER no_append BEFORE INSERT ON entry FOR EACH ROW EXECUTE FUNCTION guard_line();
DROP TRIGGER IF EXISTS protect_depr ON depreciation;
CREATE TRIGGER protect_depr BEFORE UPDATE OR DELETE ON depreciation FOR EACH ROW EXECUTE FUNCTION immutable();

-- ===== V2.0 四方联合整改建议 =====
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS account text;
ALTER TABLE period ADD COLUMN IF NOT EXISTS payroll_locked boolean default false;
ALTER TABLE store DROP CONSTRAINT IF EXISTS store_l_title_key;
ALTER TABLE store ADD COLUMN IF NOT EXISTS wc_code text;
ALTER TABLE store ADD COLUMN IF NOT EXISTS status text default '在营';
ALTER TABLE store ADD COLUMN IF NOT EXISTS confirm_status text default '已确认';
ALTER TABLE store ADD COLUMN IF NOT EXISTS source_batch text;
ALTER TABLE store ADD COLUMN IF NOT EXISTS alias text;
ALTER TABLE contract ADD COLUMN IF NOT EXISTS contract_no text;
ALTER TABLE contract ADD COLUMN IF NOT EXISTS confirmed boolean default false;
ALTER TABLE contract ADD COLUMN IF NOT EXISTS signed_date date;
ALTER TABLE contract ADD COLUMN IF NOT EXISTS min_return numeric(20,4) default 0;
ALTER TABLE contract ADD COLUMN IF NOT EXISTS tail_owner text default '门店';
ALTER TABLE contract ADD COLUMN IF NOT EXISTS carry_months int default 0;
ALTER TABLE receipt ADD COLUMN IF NOT EXISTS pay_date date;
ALTER TABLE receipt ADD COLUMN IF NOT EXISTS receipt_no text;
ALTER TABLE receipt ADD COLUMN IF NOT EXISTS attachment_sha text;
ALTER TABLE payroll ADD COLUMN IF NOT EXISTS employee_id int;
ALTER TABLE payroll ADD COLUMN IF NOT EXISTS grade int;
ALTER TABLE payroll ADD COLUMN IF NOT EXISTS hours numeric(10,2);
ALTER TABLE inbox ADD COLUMN IF NOT EXISTS flow_type text default '费用';
ALTER TABLE inbox ADD COLUMN IF NOT EXISTS approval_item text;
ALTER TABLE inbox ADD COLUMN IF NOT EXISTS summary text;

CREATE TABLE IF NOT EXISTS node_evidence(
 l int not null,p text not null,step int not null check(step between 1 and 15),due_day int,owner text,
 evidence text not null,evidence_sha text not null,status text default '已完成',reason_code text,
 actor text,ts timestamptz default now(),primary key(l,p,step),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS node_confirm(
 l int not null,p text not null,step int not null,signer_role text not null,signer_name text not null,
 decision text default '确认',note text,ts timestamptz default now(),
 primary key(l,p,step,signer_role,signer_name),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS store_source(
 id bigserial primary key,l int not null,name text not null,total int,coded int,coded_confirmed int,coded_pending int,
 uncoded int,note text,sha256 text,loaded_at timestamptz default now());
CREATE TABLE IF NOT EXISTS store_change(
 id bigserial primary key,l int not null,s text not null,change_type text not null,old_value text,new_value text,
 effective_date date,reason text,actor text,ts timestamptz default now());
CREATE TABLE IF NOT EXISTS metric_registry(
 id bigserial primary key,l int not null,code text not null,name text not null,rule text not null,value text,
 effective text,source text,active boolean default true,unique(l,code));
CREATE TABLE IF NOT EXISTS import_batch(
 id bigserial primary key,l int not null,p text not null,kind text not null,file_name text,sha256 text not null,
 mapping_version text,total_rows int,total_a numeric(20,4),total_b numeric(20,4),diff numeric(20,4),
 source_type text,status text,actor text,ts timestamptz default now(),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS recon_run(
 id bigserial primary key,l int not null,p text not null,digest text not null,rules jsonb,diff int,
 status text,actor text,ts timestamptz default now(),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS recalc_batch(
 id bigserial primary key,l int not null,p text not null,batch_digest text,recacler text,metrics_version text,
 source_sha jsonb,diff int,diff_digest text,conclusion text,file_sha text,ts timestamptz default now(),
 foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS diff_ticket(
 id bigserial primary key,l int not null,p text not null,s text,cell text,ours text,theirs text,delta numeric(20,4),
 basis_voucher text,status text default '待签',store_sign_name text,store_sign_at timestamptz,
 supervisor_sign_name text,supervisor_sign_at timestamptz,attachment_sha text,note text,
 actor text,created_at timestamptz default now(),foreign key(l,p) references period);
CREATE TABLE IF NOT EXISTS partner_roster(
 l int not null,name text not null,s text,contract_status text default '无合同',confirm_status text default '未确认',
 dispute_note text,cum_return numeric(20,4) default 0,primary key(l,name),foreign key(l,s) references store);
CREATE TABLE IF NOT EXISTS contract_tier(
 l int not null,p text not null,s text not null,partner text not null,seq int not null,threshold numeric(20,4),
 rate numeric(6,2),primary key(l,p,s,partner,seq),foreign key(l,p,s,partner) references contract);
CREATE TABLE IF NOT EXISTS member_card(
 id bigserial primary key,l int not null,s text not null,card_no text not null,principal numeric(20,4) default 0 check(principal>=0),
 gift numeric(20,4) default 0 check(gift>=0),deposit numeric(20,4) default 0 check(deposit>=0),
 status text default '正常',joined_at date,unique(l,card_no),unique(l,id),foreign key(l,s) references store);
CREATE TABLE IF NOT EXISTS member_tx(
 id bigserial primary key,l int not null,card bigint not null,p text not null,dt date not null,kind text not null,
 list_price numeric(20,4),paid numeric(20,4),discount numeric(20,4),principal_used numeric(20,4),gift_used numeric(20,4),
 recharge numeric(20,4),effective boolean,note text,actor text,ts timestamptz default now(),
 foreign key(l,card) references member_card(l,id));
CREATE TABLE IF NOT EXISTS employee(
 id bigserial primary key,l int not null,code text not null,name text not null,s text not null,grade int,status text default '在职',
 hired date,left_on date,unique(l,code),foreign key(l,s) references store);
CREATE TABLE IF NOT EXISTS payroll_grade(
 l int not null,level int not null,name text not null,rate numeric(6,2),guaranteed_hourly numeric(10,2),
 fixed_hourly numeric(10,2),note text,primary key(l,level));
CREATE TABLE IF NOT EXISTS artifact(
 id bigserial primary key,l int not null,p text,kind text not null,name text not null,sha256 text not null,meta jsonb,
 actor text,ts timestamptz default now());
CREATE TABLE IF NOT EXISTS invoice_carry(
 l int not null,p text not null,voucher bigint,output_tax numeric(20,4),input_tax numeric(20,4),payable numeric(20,4),
 digest text,primary key(l,p),foreign key(l,p) references period,foreign key(l,voucher) references voucher(l,id));
DO $$ DECLARE t text; BEGIN
FOREACH t IN ARRAY ARRAY['node_evidence','node_confirm','store_source','metric_registry','import_batch','recon_run','recalc_batch','member_tx','contract_tier','artifact','invoice_carry'] LOOP
EXECUTE format('CREATE OR REPLACE TRIGGER protect_new BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable()',t);
END LOOP; END $$;

-- ===== V2.3 期初 / 银企对账 =====
CREATE TABLE IF NOT EXISTS opening(
 l int not null,p text not null,code text not null,amt numeric(20,4) not null,
 primary key(l,p,code),foreign key(l,p) references period,foreign key(l,code) references account);
CREATE TABLE IF NOT EXISTS bank_tx(
 id bigserial primary key,l int not null,acct text not null default '1002',p text not null,
 dt date not null,summary text not null,
 inflow numeric(20,2) not null default 0 check(inflow>=0),
 outflow numeric(20,2) not null default 0 check(outflow>=0),
 balance numeric(20,2),ref text,batch text,digest text not null,
 matched_v bigint,matched_at timestamptz,status text not null default '未匹配' check(status in ('未匹配','已匹配','忽略')),
 created timestamptz default now(),unique(l,digest),
 foreign key(l,p) references period,foreign key(l,matched_v) references voucher(l,id));
CREATE INDEX IF NOT EXISTS bank_tx_period ON bank_tx(l,p,dt,id);
