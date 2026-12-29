SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;
SET default_tablespace = '';
SET default_table_access_method = heap;
CREATE TABLE public.activity (
    item_id integer NOT NULL,
    id integer NOT NULL,
    at timestamp with time zone NOT NULL,
    who text NOT NULL,
    what text NOT NULL,
    record text NOT NULL
);
CREATE TABLE public.availability (
    item_id integer NOT NULL,
    id text NOT NULL,
    kind text NOT NULL,
    start timestamp with time zone NOT NULL,
    "end" timestamp with time zone NOT NULL,
    CONSTRAINT availability_check CHECK ((start < "end")),
    CONSTRAINT availability_kind_check CHECK ((kind = ANY (ARRAY['window'::text, 'owner block'::text])))
);
CREATE TABLE public.checks (
    item_id integer NOT NULL,
    id text NOT NULL,
    loan_id text,
    moment text NOT NULL,
    accessories text[] NOT NULL,
    notes text NOT NULL,
    passed boolean
);
CREATE TABLE public.counters (
    name text NOT NULL,
    last integer NOT NULL
);
CREATE TABLE public.demo_clock (
    id integer NOT NULL,
    now timestamp with time zone NOT NULL,
    CONSTRAINT demo_clock_id_check CHECK ((id = 1))
);
CREATE SEQUENCE public.demo_codes
    START WITH 4821
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;
CREATE TABLE public.first_results (
    item_id integer NOT NULL,
    actor text NOT NULL,
    key text NOT NULL,
    asked text NOT NULL,
    status integer NOT NULL,
    body text NOT NULL
);
CREATE TABLE public.issues (
    item_id integer NOT NULL,
    id text NOT NULL,
    type text NOT NULL,
    loan_id text,
    owner_account text,
    borrower_account text,
    outcome text,
    settled_by text,
    CONSTRAINT issues_type_check CHECK ((type = ANY (ARRAY['damage'::text, 'loss'::text, 'dispute'::text])))
);
CREATE TABLE public.items (
    id integer NOT NULL,
    display_code text NOT NULL,
    owner_id text NOT NULL,
    name text NOT NULL,
    category text NOT NULL,
    description text NOT NULL,
    accessories text[] NOT NULL,
    condition_notes text NOT NULL,
    general_area text NOT NULL,
    pickup_address text NOT NULL,
    time_zone text NOT NULL,
    state text NOT NULL,
    paused boolean NOT NULL,
    borrow_now boolean NOT NULL,
    windows_added integer NOT NULL,
    blocks_added integer NOT NULL,
    told integer NOT NULL,
    name_folded text NOT NULL,
    area_folded text NOT NULL,
    wake_at timestamp with time zone,
    CONSTRAINT items_state_check CHECK ((state = ANY (ARRAY['In service'::text, 'Awaiting inspection'::text, 'Maintenance'::text, 'Missing'::text, 'Retired'::text])))
);
CREATE TABLE public.listing_keys (
    actor text NOT NULL,
    key text NOT NULL,
    asked text NOT NULL,
    item_id integer NOT NULL
);
CREATE TABLE public.loans (
    item_id integer NOT NULL,
    id text NOT NULL,
    reservation_id text NOT NULL,
    picked_up_at timestamp with time zone NOT NULL,
    due_at timestamp with time zone NOT NULL,
    return_claimed_at timestamp with time zone,
    closed_at timestamp with time zone,
    state text NOT NULL,
    CONSTRAINT loans_check CHECK (((state = ANY (ARRAY['Returned'::text, 'Lost'::text])) = (closed_at IS NOT NULL))),
    CONSTRAINT loans_state_check CHECK ((state = ANY (ARRAY['Active'::text, 'Return claimed'::text, 'Disputed'::text, 'Returned'::text, 'Lost'::text])))
);
CREATE TABLE public.members (
    id text NOT NULL,
    name text NOT NULL,
    email text NOT NULL,
    general_area text NOT NULL,
    password text NOT NULL,
    profile text NOT NULL
);
CREATE TABLE public.notifications (
    member_id text NOT NULL,
    id integer NOT NULL,
    type text NOT NULL,
    item text NOT NULL,
    record text NOT NULL,
    text text NOT NULL,
    sent_at timestamp with time zone NOT NULL,
    read boolean NOT NULL
);
CREATE TABLE public.reminders_sent (
    item_id integer NOT NULL,
    type text NOT NULL,
    record text NOT NULL
);
CREATE TABLE public.reservations (
    item_id integer NOT NULL,
    id text NOT NULL,
    borrower_id text NOT NULL,
    kind text NOT NULL,
    start timestamp with time zone NOT NULL,
    "end" timestamp with time zone NOT NULL,
    blocked_until timestamp with time zone NOT NULL,
    pickup_deadline timestamp with time zone NOT NULL,
    approval_deadline timestamp with time zone,
    pickup_code text,
    wrong_code_tries integer NOT NULL,
    state text NOT NULL,
    end_reason text,
    CONSTRAINT reservations_check CHECK ((start < "end")),
    CONSTRAINT reservations_check1 CHECK (((state = ANY (ARRAY['Declined'::text, 'Cancelled'::text, 'Expired'::text])) = (end_reason IS NOT NULL))),
    CONSTRAINT reservations_check2 CHECK (((state <> ALL (ARRAY['Confirmed'::text, 'Fulfilled'::text])) OR (pickup_code IS NOT NULL))),
    CONSTRAINT reservations_kind_check CHECK ((kind = ANY (ARRAY['Borrow now'::text, 'Book for later'::text]))),
    CONSTRAINT reservations_state_check CHECK ((state = ANY (ARRAY['Pending'::text, 'Confirmed'::text, 'Fulfilled'::text, 'Declined'::text, 'Cancelled'::text, 'Expired'::text])))
);
CREATE TABLE public.sessions (
    token_hash text NOT NULL,
    member_id text NOT NULL,
    ends_at timestamp with time zone NOT NULL
);
CREATE TABLE public.sign_in_tries (
    who text NOT NULL,
    tries timestamp with time zone[] NOT NULL
);
INSERT INTO public.activity VALUES
	(1001, 1, '2027-01-08 15:00:00+00', 'M-101', 'listed', 'EQ-1001'),
	(1002, 1, '2027-01-08 15:00:00+00', 'M-102', 'listed', 'EQ-1002'),
	(1001, 2, '2027-01-08 15:00:00+00', 'M-101', 'added W-1', 'EQ-1001'),
	(1003, 1, '2027-01-08 15:00:00+00', 'M-103', 'listed', 'EQ-1003'),
	(1004, 1, '2027-01-08 15:00:00+00', 'M-103', 'listed', 'EQ-1004'),
	(1005, 1, '2027-01-08 15:00:00+00', 'M-103', 'listed', 'EQ-1005'),
	(1006, 1, '2027-01-08 15:00:00+00', 'M-103', 'listed', 'EQ-1006'),
	(1007, 1, '2027-01-08 15:00:00+00', 'M-103', 'listed', 'EQ-1007'),
	(1008, 1, '2027-01-08 15:00:00+00', 'M-103', 'listed', 'EQ-1008'),
	(1001, 3, '2027-01-08 15:00:00+00', 'M-102', 'requested', 'R-1'),
	(1001, 4, '2027-01-08 15:00:00+00', 'M-101', 'approved', 'R-1'),
	(1001, 5, '2027-01-09 19:00:00+00', 'M-101', 'handed over', 'R-1'),
	(1001, 6, '2027-01-09 19:00:00+00', 'M-101', 'started', 'L-1'),
	(1001, 7, '2027-01-09 19:00:00+00', 'M-102', 'opened: damage', 'I-1'),
	(1001, 8, '2027-01-09 19:00:00+00', 'M-102', 'said it is back', 'L-1'),
	(1001, 9, '2027-01-09 19:00:00+00', 'M-101', 'disputed the return', 'L-1'),
	(1001, 10, '2027-01-09 19:00:00+00', 'M-101', 'opened: dispute', 'I-2'),
	(1001, 11, '2027-01-09 19:00:00+00', 'product', 'marked missing', 'EQ-1001'),
	(1003, 2, '2027-01-09 19:00:00+00', 'M-103', 'added W-1', 'EQ-1003'),
	(1003, 3, '2027-01-09 19:00:00+00', 'M-101', 'requested', 'R-1'),
	(1003, 4, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-2'),
	(1003, 5, '2027-01-09 19:00:00+00', 'M-103', 'approved', 'R-1'),
	(1003, 6, '2027-01-09 19:00:00+00', 'product', 'declined: slot taken', 'R-2'),
	(1004, 2, '2027-01-09 19:00:00+00', 'M-103', 'added W-1', 'EQ-1004'),
	(1004, 3, '2027-01-09 19:00:00+00', 'M-101', 'requested', 'R-1'),
	(1004, 4, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-2'),
	(1004, 5, '2027-01-09 19:00:00+00', 'M-103', 'approved', 'R-1'),
	(1004, 6, '2027-01-09 19:00:00+00', 'product', 'declined: slot taken', 'R-2'),
	(1005, 2, '2027-01-09 19:00:00+00', 'M-103', 'added W-1', 'EQ-1005'),
	(1005, 3, '2027-01-09 19:00:00+00', 'M-101', 'requested', 'R-1'),
	(1005, 4, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-2'),
	(1005, 5, '2027-01-09 19:00:00+00', 'M-103', 'approved', 'R-1'),
	(1005, 6, '2027-01-09 19:00:00+00', 'product', 'declined: slot taken', 'R-2'),
	(1006, 2, '2027-01-09 19:00:00+00', 'M-103', 'added W-1', 'EQ-1006'),
	(1006, 3, '2027-01-09 19:00:00+00', 'M-101', 'requested', 'R-1'),
	(1006, 4, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-2'),
	(1006, 5, '2027-01-09 19:00:00+00', 'M-103', 'approved', 'R-1'),
	(1006, 6, '2027-01-09 19:00:00+00', 'product', 'declined: slot taken', 'R-2'),
	(1007, 2, '2027-01-09 19:00:00+00', 'M-103', 'added W-1', 'EQ-1007'),
	(1007, 3, '2027-01-09 19:00:00+00', 'M-101', 'requested', 'R-1'),
	(1007, 4, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-2'),
	(1007, 5, '2027-01-09 19:00:00+00', 'M-103', 'approved', 'R-1'),
	(1007, 6, '2027-01-09 19:00:00+00', 'product', 'declined: slot taken', 'R-2'),
	(1008, 2, '2027-01-09 19:00:00+00', 'M-103', 'added W-1', 'EQ-1008'),
	(1008, 3, '2027-01-09 19:00:00+00', 'M-101', 'requested', 'R-1'),
	(1008, 4, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-2'),
	(1008, 5, '2027-01-09 19:00:00+00', 'M-103', 'approved', 'R-1'),
	(1008, 6, '2027-01-09 19:00:00+00', 'product', 'declined: slot taken', 'R-2'),
	(1003, 7, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-3'),
	(1003, 8, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-3'),
	(1003, 9, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-4'),
	(1003, 10, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-4'),
	(1003, 11, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-5'),
	(1003, 12, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-5'),
	(1003, 13, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-6'),
	(1003, 14, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-6'),
	(1003, 15, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-7'),
	(1003, 16, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-7'),
	(1003, 17, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-8'),
	(1003, 18, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-8'),
	(1003, 19, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-9'),
	(1003, 20, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-9'),
	(1003, 21, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-10'),
	(1003, 22, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-10'),
	(1003, 23, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-11'),
	(1003, 24, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-11'),
	(1003, 25, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-12'),
	(1003, 26, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-12'),
	(1003, 27, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-13'),
	(1003, 28, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-13'),
	(1003, 29, '2027-01-09 19:00:00+00', 'M-102', 'requested', 'R-14'),
	(1003, 30, '2027-01-09 19:00:00+00', 'M-102', 'withdrew', 'R-14');
INSERT INTO public.availability VALUES
	(1001, 'W-1', 'window', '2027-01-08 14:00:00+00', '2027-01-20 23:00:00+00'),
	(1003, 'W-1', 'window', '2027-01-08 15:00:00+00', '2027-01-21 00:00:00+00'),
	(1004, 'W-1', 'window', '2027-01-08 15:00:00+00', '2027-01-21 00:00:00+00'),
	(1005, 'W-1', 'window', '2027-01-08 15:00:00+00', '2027-01-21 00:00:00+00'),
	(1006, 'W-1', 'window', '2027-01-08 15:00:00+00', '2027-01-21 00:00:00+00'),
	(1007, 'W-1', 'window', '2027-01-08 15:00:00+00', '2027-01-21 00:00:00+00'),
	(1008, 'W-1', 'window', '2027-01-08 15:00:00+00', '2027-01-21 00:00:00+00');
INSERT INTO public.checks VALUES
	(1001, 'C-1', 'L-1', 'at pickup', '{"two batteries",charger}', 'Good', NULL);
INSERT INTO public.counters VALUES
	('changes of M-102', 34),
	('notifications of M-103', 36),
	('members', 103),
	('items', 1008),
	('changes of M-101', 11),
	('changes of M-103', 18),
	('notifications of M-101', 13),
	('notifications of M-102', 12);
INSERT INTO public.demo_clock VALUES
	(1, '2027-01-10 00:00:00+00');
INSERT INTO public.first_results VALUES
	(1001, 'M-101', '3d19948e-aac7-4aee-be81-f775616f1fc4', 'POST /api/items/EQ-1001/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1001", "name": "Cordless power drill", "category": "Power tools", "description": "Cordless drill with carrying case", "accessories": ["two batteries", "charger"], "condition_notes": "Good", "general_area": "Ann Arbor, MI", "time_zone": "America/Detroit", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-08T10:00:00-05:00", "owner": {"id": "M-101", "name": "Ana", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "12 Example Street, Ann Arbor", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-05:00", "end": "2027-01-20T18:00:00-05:00"}], "next_free": {"start": "2027-01-08T10:00:00-05:00", "end": "2027-01-08T11:00:00-05:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1001, 'M-102', 'b5229bfa-09f9-490d-b72d-50b119f9901e', 'POST /api/items/EQ-1001/reservations {"kind":"Book for later","end":"2027-01-09T17:00:00","start":"2027-01-09T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1001", "item_name": "Cordless power drill", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-09T14:00:00-05:00", "end": "2027-01-09T17:00:00-05:00", "approval_deadline": "2027-01-09T10:00:00-05:00", "pickup_deadline": "2027-01-09T14:30:00-05:00", "borrower": "Ben", "mine": true}'),
	(1001, 'M-101', '029f75c3-b2f0-4460-85cc-8dc3da6f0b62', 'POST /api/items/EQ-1001/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1001", "item_name": "Cordless power drill", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-09T14:00:00-05:00", "end": "2027-01-09T17:00:00-05:00", "approval_deadline": "2027-01-09T10:00:00-05:00", "pickup_deadline": "2027-01-09T14:30:00-05:00", "borrower": "Ben", "mine": false}'),
	(1001, 'M-101', '600cc95e-e608-4ba6-b0c7-dc40e546669f', 'POST /api/items/EQ-1001/reservations/R-1/handover {"code":"4821","condition":"Good","without":[]}', 200, '{"code": "EQ-1001", "name": "Cordless power drill", "category": "Power tools", "description": "Cordless drill with carrying case", "accessories": ["two batteries", "charger"], "condition_notes": "Good", "general_area": "Ann Arbor, MI", "time_zone": "America/Detroit", "state": "In service", "ready": false, "on_loan": true, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": {"id": "L-1", "item": "EQ-1001", "item_name": "Cordless power drill", "state": "Active", "reservation": "R-1", "borrower": "Ben", "mine": false, "picked_up_at": "2027-01-09T14:00:00-05:00", "due_at": "2027-01-09T17:00:00-05:00", "overdue": false, "answer_by": null, "closed_at": null}, "issues": [], "now": "2027-01-09T14:00:00-05:00", "owner": {"id": "M-101", "name": "Ana", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "12 Example Street, Ann Arbor", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-05:00", "end": "2027-01-20T18:00:00-05:00"}, {"id": "R-1", "what": "taken", "start": "2027-01-09T14:00:00-05:00", "end": "2027-01-09T17:30:00-05:00"}], "next_free": {"start": "2027-01-09T17:30:00-05:00", "end": "2027-01-09T18:30:00-05:00"}, "checks": [{"id": "C-1", "loan": "L-1", "moment": "at pickup", "accessories": ["two batteries", "charger"], "notes": "Good", "passed": null}], "settled_issues": [], "warning": null}'),
	(1001, 'M-102', '840e9a05-fad7-49dc-ab65-108faaff102a', 'POST /api/items/EQ-1001/reports/damage {"account":"The chuck is bent"}', 200, '{"code": "EQ-1001", "name": "Cordless power drill", "category": "Power tools", "description": "Cordless drill with carrying case", "accessories": ["two batteries", "charger"], "condition_notes": "Good", "general_area": "Ann Arbor, MI", "time_zone": "America/Detroit", "state": "In service", "ready": false, "on_loan": true, "paused": false, "borrow_now": true, "open_to_requests": false, "mine": false, "reservations": [], "loan": {"id": "L-1", "item": "EQ-1001", "item_name": "Cordless power drill", "state": "Active", "reservation": "R-1", "borrower": "Ben", "mine": true, "picked_up_at": "2027-01-09T14:00:00-05:00", "due_at": "2027-01-09T17:00:00-05:00", "overdue": false, "answer_by": null, "closed_at": null}, "issues": [{"id": "I-1", "type": "damage", "owner_account": null, "borrower_account": "The chuck is bent", "outcome": null, "settled_by": null}], "now": "2027-01-09T14:00:00-05:00", "owner": {"id": "M-101", "name": "Ana", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": null, "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-05:00", "end": "2027-01-20T18:00:00-05:00"}, {"id": "R-1", "what": "taken", "start": "2027-01-09T14:00:00-05:00", "end": "2027-01-09T17:30:00-05:00"}], "next_free": null, "checks": [{"id": "C-1", "loan": "L-1", "moment": "at pickup", "accessories": ["two batteries", "charger"], "notes": "Good", "passed": null}], "settled_issues": [], "warning": null}'),
	(1001, 'M-102', 'd6863430-228b-4dd0-8bad-3a20dd10d3d0', 'POST /api/items/EQ-1001/steps/claim ', 200, '{"code": "EQ-1001", "name": "Cordless power drill", "category": "Power tools", "description": "Cordless drill with carrying case", "accessories": ["two batteries", "charger"], "condition_notes": "Good", "general_area": "Ann Arbor, MI", "time_zone": "America/Detroit", "state": "In service", "ready": false, "on_loan": true, "paused": false, "borrow_now": true, "open_to_requests": false, "mine": false, "reservations": [], "loan": {"id": "L-1", "item": "EQ-1001", "item_name": "Cordless power drill", "state": "Return claimed", "reservation": "R-1", "borrower": "Ben", "mine": true, "picked_up_at": "2027-01-09T14:00:00-05:00", "due_at": "2027-01-09T17:00:00-05:00", "overdue": false, "answer_by": "2027-01-11T14:00:00-05:00", "closed_at": null}, "issues": [{"id": "I-1", "type": "damage", "owner_account": null, "borrower_account": "The chuck is bent", "outcome": null, "settled_by": null}], "now": "2027-01-09T14:00:00-05:00", "owner": {"id": "M-101", "name": "Ana", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": null, "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-05:00", "end": "2027-01-20T18:00:00-05:00"}, {"id": "R-1", "what": "taken", "start": "2027-01-09T14:00:00-05:00", "end": "2027-01-09T17:30:00-05:00"}], "next_free": null, "checks": [{"id": "C-1", "loan": "L-1", "moment": "at pickup", "accessories": ["two batteries", "charger"], "notes": "Good", "passed": null}], "settled_issues": [], "warning": null}'),
	(1003, 'M-103', 'b1620813-8ac5-4ce0-aee0-8eeea9678c8b', 'POST /api/items/EQ-1003/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1003", "name": "Ladder 0", "category": "Hobby or maker equipment", "description": "Tall", "accessories": [], "condition_notes": "Good", "general_area": "Chicago, IL", "time_zone": "America/Chicago", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-09T13:00:00-06:00", "owner": {"id": "M-103", "name": "Cal", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "1 Elm Street", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-06:00", "end": "2027-01-20T18:00:00-06:00"}], "next_free": {"start": "2027-01-09T13:00:00-06:00", "end": "2027-01-09T14:00:00-06:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1001, 'M-101', 'a8e6d968-51a9-490f-90d8-de896c382eba', 'POST /api/items/EQ-1001/reports/dispute {"account":"not here"}', 200, '{"code": "EQ-1001", "name": "Cordless power drill", "category": "Power tools", "description": "Cordless drill with carrying case", "accessories": ["two batteries", "charger"], "condition_notes": "Good", "general_area": "Ann Arbor, MI", "time_zone": "America/Detroit", "state": "Missing", "ready": false, "on_loan": true, "paused": false, "borrow_now": true, "open_to_requests": false, "mine": true, "reservations": [], "loan": {"id": "L-1", "item": "EQ-1001", "item_name": "Cordless power drill", "state": "Disputed", "reservation": "R-1", "borrower": "Ben", "mine": false, "picked_up_at": "2027-01-09T14:00:00-05:00", "due_at": "2027-01-09T17:00:00-05:00", "overdue": false, "answer_by": "2027-01-11T14:00:00-05:00", "closed_at": null}, "issues": [{"id": "I-1", "type": "damage", "owner_account": null, "borrower_account": "The chuck is bent", "outcome": null, "settled_by": null}, {"id": "I-2", "type": "dispute", "owner_account": "not here", "borrower_account": null, "outcome": null, "settled_by": null}], "now": "2027-01-09T14:00:00-05:00", "owner": {"id": "M-101", "name": "Ana", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "12 Example Street, Ann Arbor", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-05:00", "end": "2027-01-20T18:00:00-05:00"}, {"id": "R-1", "what": "taken", "start": "2027-01-09T14:00:00-05:00", "end": "2027-01-09T17:30:00-05:00"}], "next_free": null, "checks": [{"id": "C-1", "loan": "L-1", "moment": "at pickup", "accessories": ["two batteries", "charger"], "notes": "Good", "passed": null}], "settled_issues": [], "warning": null}'),
	(1003, 'M-101', 'f517b7e1-62c9-4e4b-aed8-567da7f29162', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": true}'),
	(1003, 'M-103', '1de7a816-8f9c-402c-ae47-49c9f9dbc188', 'POST /api/items/EQ-1003/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": false}'),
	(1004, 'M-101', '4db9dc83-c474-4506-b87f-36d384ceb7c3', 'POST /api/items/EQ-1004/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1004", "item_name": "Ladder 1", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": true}'),
	(1004, 'M-103', 'cf913ebb-6281-4918-8e89-a71166c6647f', 'POST /api/items/EQ-1004/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1004", "item_name": "Ladder 1", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": false}'),
	(1005, 'M-101', '2eea632e-b4b3-4e8b-977c-98c81925f41d', 'POST /api/items/EQ-1005/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1005", "item_name": "Ladder 2", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": true}'),
	(1005, 'M-103', '575a36c0-2772-4ff4-ad6c-408124e4deef', 'POST /api/items/EQ-1005/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1005", "item_name": "Ladder 2", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": false}'),
	(1006, 'M-101', '19a2f604-6a2b-4d2c-be12-7b965e1cc967', 'POST /api/items/EQ-1006/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1006", "item_name": "Ladder 3", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": true}'),
	(1006, 'M-103', 'dfd0e4ab-ff00-49a6-97f5-1c87bd1b21bc', 'POST /api/items/EQ-1006/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1006", "item_name": "Ladder 3", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": false}'),
	(1007, 'M-101', 'bd234f9e-14c7-438a-b77e-416a8aa0eec3', 'POST /api/items/EQ-1007/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1007", "item_name": "Ladder 4", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": true}'),
	(1007, 'M-103', 'fefcf40d-fd6b-4a38-b40d-7e39ea54fc63', 'POST /api/items/EQ-1007/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1007", "item_name": "Ladder 4", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": false}'),
	(1008, 'M-101', '0e21d9c1-8ee8-426e-bf51-a89eb979f076', 'POST /api/items/EQ-1008/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-1", "item": "EQ-1008", "item_name": "Ladder 5", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": true}'),
	(1008, 'M-103', '1de91924-9904-4496-894f-9e86e512fad9', 'POST /api/items/EQ-1008/reservations/R-1/approve ', 200, '{"id": "R-1", "item": "EQ-1008", "item_name": "Ladder 5", "kind": "Book for later", "state": "Confirmed", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ana", "mine": false}'),
	(1003, 'M-102', 'dfb18e9b-a400-4883-ba70-485b348e40c5', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-2", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1004, 'M-103', '8f6a4bb8-9153-48b3-a686-8dd87e70ca5d', 'POST /api/items/EQ-1004/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1004", "name": "Ladder 1", "category": "Hobby or maker equipment", "description": "Tall", "accessories": [], "condition_notes": "Good", "general_area": "Chicago, IL", "time_zone": "America/Chicago", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-09T13:00:00-06:00", "owner": {"id": "M-103", "name": "Cal", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "1 Elm Street", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-06:00", "end": "2027-01-20T18:00:00-06:00"}], "next_free": {"start": "2027-01-09T13:00:00-06:00", "end": "2027-01-09T14:00:00-06:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1004, 'M-102', '28c72b31-bd73-4f96-aead-84ef2c8a6a91', 'POST /api/items/EQ-1004/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-2", "item": "EQ-1004", "item_name": "Ladder 1", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1005, 'M-103', '0d971dc4-6c0d-401c-95da-3142df3d0655', 'POST /api/items/EQ-1005/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1005", "name": "Ladder 2", "category": "Hobby or maker equipment", "description": "Tall", "accessories": [], "condition_notes": "Good", "general_area": "Chicago, IL", "time_zone": "America/Chicago", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-09T13:00:00-06:00", "owner": {"id": "M-103", "name": "Cal", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "1 Elm Street", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-06:00", "end": "2027-01-20T18:00:00-06:00"}], "next_free": {"start": "2027-01-09T13:00:00-06:00", "end": "2027-01-09T14:00:00-06:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1005, 'M-102', 'fe8259ac-5afc-4b38-9311-a2e8d494eaf1', 'POST /api/items/EQ-1005/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-2", "item": "EQ-1005", "item_name": "Ladder 2", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1006, 'M-103', 'c3505330-652b-4225-b4c7-3f2aeaf12b2d', 'POST /api/items/EQ-1006/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1006", "name": "Ladder 3", "category": "Hobby or maker equipment", "description": "Tall", "accessories": [], "condition_notes": "Good", "general_area": "Chicago, IL", "time_zone": "America/Chicago", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-09T13:00:00-06:00", "owner": {"id": "M-103", "name": "Cal", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "1 Elm Street", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-06:00", "end": "2027-01-20T18:00:00-06:00"}], "next_free": {"start": "2027-01-09T13:00:00-06:00", "end": "2027-01-09T14:00:00-06:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1006, 'M-102', '76dd6c7e-8afb-4f12-a75f-3d1948c4dc74', 'POST /api/items/EQ-1006/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-2", "item": "EQ-1006", "item_name": "Ladder 3", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1007, 'M-103', '0bf6e8b7-51dd-4f11-87bc-a612bc543f7b', 'POST /api/items/EQ-1007/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1007", "name": "Ladder 4", "category": "Hobby or maker equipment", "description": "Tall", "accessories": [], "condition_notes": "Good", "general_area": "Chicago, IL", "time_zone": "America/Chicago", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-09T13:00:00-06:00", "owner": {"id": "M-103", "name": "Cal", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "1 Elm Street", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-06:00", "end": "2027-01-20T18:00:00-06:00"}], "next_free": {"start": "2027-01-09T13:00:00-06:00", "end": "2027-01-09T14:00:00-06:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1007, 'M-102', 'ed54ed27-3ad8-415e-a026-e2a2723190fe', 'POST /api/items/EQ-1007/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-2", "item": "EQ-1007", "item_name": "Ladder 4", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1008, 'M-103', 'ce5d4bd1-e441-4ac9-8ea3-57301c69eaba', 'POST /api/items/EQ-1008/windows {"start":"2027-01-08T09:00:00","end":"2027-01-20T18:00:00","weeks":1}', 200, '{"code": "EQ-1008", "name": "Ladder 5", "category": "Hobby or maker equipment", "description": "Tall", "accessories": [], "condition_notes": "Good", "general_area": "Chicago, IL", "time_zone": "America/Chicago", "state": "In service", "ready": true, "on_loan": false, "paused": false, "borrow_now": true, "open_to_requests": true, "mine": true, "reservations": [], "loan": null, "issues": [], "now": "2027-01-09T13:00:00-06:00", "owner": {"id": "M-103", "name": "Cal", "general_area": "Ann Arbor, MI", "profile": ""}, "pickup_address": "1 Elm Street", "calendar": [{"id": "W-1", "what": "open", "start": "2027-01-08T09:00:00-06:00", "end": "2027-01-20T18:00:00-06:00"}], "next_free": {"start": "2027-01-09T13:00:00-06:00", "end": "2027-01-09T14:00:00-06:00"}, "checks": [], "settled_issues": [], "warning": null}'),
	(1003, 'M-102', '6bcec291-1f64-49b1-a48c-09c6a12b7c3f', 'POST /api/items/EQ-1003/reservations/R-3/withdraw ', 200, '{"id": "R-3", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1008, 'M-102', '7d399974-393d-4671-ad38-e015970a62be', 'POST /api/items/EQ-1008/reservations {"kind":"Book for later","end":"2027-01-12T17:00:00","start":"2027-01-12T14:00:00"}', 200, '{"id": "R-2", "item": "EQ-1008", "item_name": "Ladder 5", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-12T14:00:00-06:00", "end": "2027-01-12T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-12T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '5e36aa88-8f05-4c34-9a5f-352f023aead2', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-3", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '6977d306-d3a1-48ff-b225-0a761e671b78', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-4", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'c1b19823-d380-4418-a3c1-d03f9119567f', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-5", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'a2c89cfd-e8e5-4850-a5e7-8db4482d1df6', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-6", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '895f514a-afb8-4eeb-90d6-d6addcc8a426', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-7", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '643c5fba-f58d-4ac6-9d7c-6a34509a7765', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-8", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '632d4368-2162-40b3-a32e-57a7f4b948a6', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-9", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '017c9832-adc0-4ad6-b926-1adadb88bf65', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-10", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '76210673-38c3-4c20-b845-7135dcd26d76', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-11", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'e34e8594-29bf-48bf-afe6-c4d23ace8a91', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-12", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '5dd405dc-d9b4-4adf-88a1-bbba577f179a', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-13", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '90336838-dbe0-446f-92a5-5fdb4e1bb76a', 'POST /api/items/EQ-1003/reservations {"kind":"Book for later","end":"2027-01-14T17:00:00","start":"2027-01-14T14:00:00"}', 200, '{"id": "R-14", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Pending", "reason": null, "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'cdf82488-f85c-49a2-b19f-4871a43f121c', 'POST /api/items/EQ-1003/reservations/R-4/withdraw ', 200, '{"id": "R-4", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'ef4677f5-3fc4-40cd-957e-342bc3511ccb', 'POST /api/items/EQ-1003/reservations/R-5/withdraw ', 200, '{"id": "R-5", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '732950e7-7328-4403-982f-42290a9c03ed', 'POST /api/items/EQ-1003/reservations/R-6/withdraw ', 200, '{"id": "R-6", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '8f2dca89-76a5-4196-95d8-8f81dcb4b06a', 'POST /api/items/EQ-1003/reservations/R-7/withdraw ', 200, '{"id": "R-7", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'c298bbf4-51c1-4f71-9c4d-69ee52d52f40', 'POST /api/items/EQ-1003/reservations/R-8/withdraw ', 200, '{"id": "R-8", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'd4d3565c-7527-4b63-9662-4c0d7542f980', 'POST /api/items/EQ-1003/reservations/R-9/withdraw ', 200, '{"id": "R-9", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '262edcc2-1a2b-4399-9c94-8f18e76ad767', 'POST /api/items/EQ-1003/reservations/R-10/withdraw ', 200, '{"id": "R-10", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '5e40390f-8f83-48f0-83e2-663be33e876f', 'POST /api/items/EQ-1003/reservations/R-11/withdraw ', 200, '{"id": "R-11", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', '40cd9ab8-b71a-4dd7-9f18-fe5c5efd9a20', 'POST /api/items/EQ-1003/reservations/R-12/withdraw ', 200, '{"id": "R-12", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'ef258e13-7a4e-440e-8162-cf74aec7c880', 'POST /api/items/EQ-1003/reservations/R-13/withdraw ', 200, '{"id": "R-13", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}'),
	(1003, 'M-102', 'bc6eb0e0-9121-49ac-adb7-e7a94b6d7607', 'POST /api/items/EQ-1003/reservations/R-14/withdraw ', 200, '{"id": "R-14", "item": "EQ-1003", "item_name": "Ladder 0", "kind": "Book for later", "state": "Cancelled", "reason": "withdrawn", "start": "2027-01-14T14:00:00-06:00", "end": "2027-01-14T17:00:00-06:00", "approval_deadline": "2027-01-10T13:00:00-06:00", "pickup_deadline": "2027-01-14T14:30:00-06:00", "borrower": "Ben", "mine": true}');
INSERT INTO public.issues VALUES
	(1001, 'I-1', 'damage', 'L-1', NULL, 'The chuck is bent', NULL, NULL),
	(1001, 'I-2', 'dispute', 'L-1', 'not here', NULL, NULL, NULL);
INSERT INTO public.items VALUES
	(1002, 'EQ-1002', 'M-102', 'Four-person tent', 'Camping and outdoor gear', 'Dome tent with a rain cover', '{poles,"12 pegs"}', 'Good', 'Ann Arbor, MI', '30 Sample Road, Ann Arbor', 'America/Detroit', 'In service', false, true, 0, 0, 0, 'four-person tent', 'ann arbor, mi', NULL),
	(1001, 'EQ-1001', 'M-101', 'Cordless power drill', 'Power tools', 'Cordless drill with carrying case', '{"two batteries",charger}', 'Good', 'Ann Arbor, MI', '12 Example Street, Ann Arbor', 'America/Detroit', 'Missing', false, true, 1, 0, 11, 'cordless power drill', 'ann arbor, mi', NULL),
	(1007, 'EQ-1007', 'M-103', 'Ladder 4', 'Hobby or maker equipment', 'Tall', '{}', 'Good', 'Chicago, IL', '1 Elm Street', 'America/Chicago', 'In service', false, true, 1, 0, 6, 'ladder 4', 'chicago, il', '2027-01-12 19:00:00+00'),
	(1004, 'EQ-1004', 'M-103', 'Ladder 1', 'Hobby or maker equipment', 'Tall', '{}', 'Good', 'Chicago, IL', '1 Elm Street', 'America/Chicago', 'In service', false, true, 1, 0, 6, 'ladder 1', 'chicago, il', '2027-01-12 19:00:00+00'),
	(1008, 'EQ-1008', 'M-103', 'Ladder 5', 'Hobby or maker equipment', 'Tall', '{}', 'Good', 'Chicago, IL', '1 Elm Street', 'America/Chicago', 'In service', false, true, 1, 0, 6, 'ladder 5', 'chicago, il', '2027-01-12 19:00:00+00'),
	(1005, 'EQ-1005', 'M-103', 'Ladder 2', 'Hobby or maker equipment', 'Tall', '{}', 'Good', 'Chicago, IL', '1 Elm Street', 'America/Chicago', 'In service', false, true, 1, 0, 6, 'ladder 2', 'chicago, il', '2027-01-12 19:00:00+00'),
	(1006, 'EQ-1006', 'M-103', 'Ladder 3', 'Hobby or maker equipment', 'Tall', '{}', 'Good', 'Chicago, IL', '1 Elm Street', 'America/Chicago', 'In service', false, true, 1, 0, 6, 'ladder 3', 'chicago, il', '2027-01-12 19:00:00+00'),
	(1003, 'EQ-1003', 'M-103', 'Ladder 0', 'Hobby or maker equipment', 'Tall', '{}', 'Good', 'Chicago, IL', '1 Elm Street', 'America/Chicago', 'In service', false, true, 1, 0, 30, 'ladder 0', 'chicago, il', '2027-01-12 19:00:00+00');
INSERT INTO public.listing_keys VALUES
	('M-103', 'l0', '{''name'': ''Ladder 0'', ''category'': <Category.HOBBY: ''Hobby or maker equipment''>, ''description'': ''Tall'', ''accessories'': [], ''condition_notes'': ''Good'', ''general_area'': ''Chicago, IL'', ''pickup_address'': ''1 Elm Street'', ''time_zone'': zoneinfo.ZoneInfo(key=''America/Chicago'')}', 1003),
	('M-103', 'l1', '{''name'': ''Ladder 1'', ''category'': <Category.HOBBY: ''Hobby or maker equipment''>, ''description'': ''Tall'', ''accessories'': [], ''condition_notes'': ''Good'', ''general_area'': ''Chicago, IL'', ''pickup_address'': ''1 Elm Street'', ''time_zone'': zoneinfo.ZoneInfo(key=''America/Chicago'')}', 1004),
	('M-103', 'l2', '{''name'': ''Ladder 2'', ''category'': <Category.HOBBY: ''Hobby or maker equipment''>, ''description'': ''Tall'', ''accessories'': [], ''condition_notes'': ''Good'', ''general_area'': ''Chicago, IL'', ''pickup_address'': ''1 Elm Street'', ''time_zone'': zoneinfo.ZoneInfo(key=''America/Chicago'')}', 1005),
	('M-103', 'l3', '{''name'': ''Ladder 3'', ''category'': <Category.HOBBY: ''Hobby or maker equipment''>, ''description'': ''Tall'', ''accessories'': [], ''condition_notes'': ''Good'', ''general_area'': ''Chicago, IL'', ''pickup_address'': ''1 Elm Street'', ''time_zone'': zoneinfo.ZoneInfo(key=''America/Chicago'')}', 1006),
	('M-103', 'l4', '{''name'': ''Ladder 4'', ''category'': <Category.HOBBY: ''Hobby or maker equipment''>, ''description'': ''Tall'', ''accessories'': [], ''condition_notes'': ''Good'', ''general_area'': ''Chicago, IL'', ''pickup_address'': ''1 Elm Street'', ''time_zone'': zoneinfo.ZoneInfo(key=''America/Chicago'')}', 1007),
	('M-103', 'l5', '{''name'': ''Ladder 5'', ''category'': <Category.HOBBY: ''Hobby or maker equipment''>, ''description'': ''Tall'', ''accessories'': [], ''condition_notes'': ''Good'', ''general_area'': ''Chicago, IL'', ''pickup_address'': ''1 Elm Street'', ''time_zone'': zoneinfo.ZoneInfo(key=''America/Chicago'')}', 1008);
INSERT INTO public.loans VALUES
	(1001, 'L-1', 'R-1', '2027-01-09 19:00:00+00', '2027-01-09 22:00:00+00', '2027-01-09 19:00:00+00', NULL, 'Disputed');
INSERT INTO public.members VALUES
	('M-101', 'Ana', 'ana@example.com', 'Ann Arbor, MI', 'ef8fe582bcf050000eb5065256153c4c:2b5245d37fdcba4ca8db11e313ee63bcc4aa07250aa5626fafd1e6bbe919b7855f7034ad4b555b3a57437f3d0747eab99d1c4eee40e5e6f147c3878addeb2775', ''),
	('M-102', 'Ben', 'ben@example.com', 'Ann Arbor, MI', 'ce3029feb930df29f827833c054b9bd4:573a36f24a73c1f38f49ca2fc4b2744fa84a67a5ce75fff64acb364321854efe193e8920d611decc80bfa3b9d55189b1a6c90c85701973ae32dd7e32a2bdec5f', ''),
	('M-103', 'Cal', 'cal@example.com', 'Ann Arbor, MI', 'd9e428a66912f0916a739b5ceace34d3:ed95d537eb9e3ab7d0c57d9d34f0d59f27c708872e81df91135a3ec29456cca33fb4f59542a2b25794dc1ce8fd09a7953d59371a36d285814062d6c4dd3273b4', '');
INSERT INTO public.notifications VALUES
	('M-101', 1, 'Reservation requested', 'EQ-1001', 'R-1', 'Ben asks for Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.', '2027-01-08 15:00:00+00', false),
	('M-102', 1, 'Reservation confirmed', 'EQ-1001', 'R-1', 'Confirmed: Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-08 15:00:00+00', false),
	('M-101', 2, 'Reminder: pickup is near', 'EQ-1001', 'R-1', 'Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-102', 2, 'Reminder: pickup is near', 'EQ-1001', 'R-1', 'Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 3, 'Loan started', 'EQ-1001', 'L-1', 'Ben has Cordless power drill (EQ-1001). It is due Sat, Jan 9, 2027, 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-102', 3, 'Loan started', 'EQ-1001', 'L-1', 'Ben has Cordless power drill (EQ-1001). It is due Sat, Jan 9, 2027, 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 4, 'Issue reported', 'EQ-1001', 'I-1', 'A report about Cordless power drill (EQ-1001) was opened: damage.', '2027-01-09 19:00:00+00', false),
	('M-102', 4, 'Issue reported', 'EQ-1001', 'I-1', 'A report about Cordless power drill (EQ-1001) was opened: damage.', '2027-01-09 19:00:00+00', false),
	('M-101', 5, 'Return claimed', 'EQ-1001', 'L-1', 'Ben says that Cordless power drill (EQ-1001) is back. Is it?', '2027-01-09 19:00:00+00', false),
	('M-101', 6, 'Return disputed', 'EQ-1001', 'L-1', 'The return of Cordless power drill (EQ-1001) is disputed. An operator will settle it.', '2027-01-09 19:00:00+00', false),
	('M-101', 7, 'Issue reported', 'EQ-1001', 'I-2', 'A report about Cordless power drill (EQ-1001) was opened: dispute.', '2027-01-09 19:00:00+00', false),
	('M-102', 5, 'Return disputed', 'EQ-1001', 'L-1', 'The return of Cordless power drill (EQ-1001) is disputed. An operator will settle it.', '2027-01-09 19:00:00+00', false),
	('M-102', 6, 'Issue reported', 'EQ-1001', 'I-2', 'A report about Cordless power drill (EQ-1001) was opened: dispute.', '2027-01-09 19:00:00+00', false),
	('M-103', 1, 'Reservation requested', 'EQ-1003', 'R-1', 'Ana asks for Ladder 0 (EQ-1003), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 2, 'Reservation requested', 'EQ-1003', 'R-2', 'Ben asks for Ladder 0 (EQ-1003), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 8, 'Reservation confirmed', 'EQ-1003', 'R-1', 'Confirmed: Ladder 0 (EQ-1003), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-09 19:00:00+00', false),
	('M-102', 7, 'Reservation declined', 'EQ-1003', 'R-2', 'Declined: Ladder 0 (EQ-1003), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The slot is taken. The next free time is Tue, Jan 12, 2027, 5:30 PM to 8:30 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 3, 'Reservation requested', 'EQ-1004', 'R-1', 'Ana asks for Ladder 1 (EQ-1004), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 4, 'Reservation requested', 'EQ-1004', 'R-2', 'Ben asks for Ladder 1 (EQ-1004), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 9, 'Reservation confirmed', 'EQ-1004', 'R-1', 'Confirmed: Ladder 1 (EQ-1004), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-09 19:00:00+00', false),
	('M-102', 8, 'Reservation declined', 'EQ-1004', 'R-2', 'Declined: Ladder 1 (EQ-1004), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The slot is taken. The next free time is Tue, Jan 12, 2027, 5:30 PM to 8:30 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 5, 'Reservation requested', 'EQ-1005', 'R-1', 'Ana asks for Ladder 2 (EQ-1005), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 6, 'Reservation requested', 'EQ-1005', 'R-2', 'Ben asks for Ladder 2 (EQ-1005), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 10, 'Reservation confirmed', 'EQ-1005', 'R-1', 'Confirmed: Ladder 2 (EQ-1005), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-09 19:00:00+00', false),
	('M-102', 9, 'Reservation declined', 'EQ-1005', 'R-2', 'Declined: Ladder 2 (EQ-1005), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The slot is taken. The next free time is Tue, Jan 12, 2027, 5:30 PM to 8:30 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 7, 'Reservation requested', 'EQ-1006', 'R-1', 'Ana asks for Ladder 3 (EQ-1006), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 8, 'Reservation requested', 'EQ-1006', 'R-2', 'Ben asks for Ladder 3 (EQ-1006), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 11, 'Reservation confirmed', 'EQ-1006', 'R-1', 'Confirmed: Ladder 3 (EQ-1006), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-09 19:00:00+00', false),
	('M-102', 10, 'Reservation declined', 'EQ-1006', 'R-2', 'Declined: Ladder 3 (EQ-1006), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The slot is taken. The next free time is Tue, Jan 12, 2027, 5:30 PM to 8:30 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 9, 'Reservation requested', 'EQ-1007', 'R-1', 'Ana asks for Ladder 4 (EQ-1007), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 10, 'Reservation requested', 'EQ-1007', 'R-2', 'Ben asks for Ladder 4 (EQ-1007), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 12, 'Reservation confirmed', 'EQ-1007', 'R-1', 'Confirmed: Ladder 4 (EQ-1007), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-09 19:00:00+00', false),
	('M-102', 11, 'Reservation declined', 'EQ-1007', 'R-2', 'Declined: Ladder 4 (EQ-1007), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The slot is taken. The next free time is Tue, Jan 12, 2027, 5:30 PM to 8:30 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 11, 'Reservation requested', 'EQ-1008', 'R-1', 'Ana asks for Ladder 5 (EQ-1008), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 12, 'Reservation requested', 'EQ-1008', 'R-2', 'Ben asks for Ladder 5 (EQ-1008), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-101', 13, 'Reservation confirmed', 'EQ-1008', 'R-1', 'Confirmed: Ladder 5 (EQ-1008), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The pickup code is under My borrowing.', '2027-01-09 19:00:00+00', false),
	('M-102', 12, 'Reservation declined', 'EQ-1008', 'R-2', 'Declined: Ladder 5 (EQ-1008), Tue, Jan 12, 2027, 2:00 PM to 5:00 PM. The slot is taken. The next free time is Tue, Jan 12, 2027, 5:30 PM to 8:30 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 13, 'Reservation requested', 'EQ-1003', 'R-3', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 14, 'Reservation cancelled', 'EQ-1003', 'R-3', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 15, 'Reservation requested', 'EQ-1003', 'R-4', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 16, 'Reservation cancelled', 'EQ-1003', 'R-4', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 17, 'Reservation requested', 'EQ-1003', 'R-5', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 18, 'Reservation cancelled', 'EQ-1003', 'R-5', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 19, 'Reservation requested', 'EQ-1003', 'R-6', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 20, 'Reservation cancelled', 'EQ-1003', 'R-6', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 22, 'Reservation cancelled', 'EQ-1003', 'R-7', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 24, 'Reservation cancelled', 'EQ-1003', 'R-8', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 26, 'Reservation cancelled', 'EQ-1003', 'R-9', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 28, 'Reservation cancelled', 'EQ-1003', 'R-10', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 30, 'Reservation cancelled', 'EQ-1003', 'R-11', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 32, 'Reservation cancelled', 'EQ-1003', 'R-12', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 34, 'Reservation cancelled', 'EQ-1003', 'R-13', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 36, 'Reservation cancelled', 'EQ-1003', 'R-14', 'Ben withdrew the request for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 21, 'Reservation requested', 'EQ-1003', 'R-7', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 23, 'Reservation requested', 'EQ-1003', 'R-8', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 25, 'Reservation requested', 'EQ-1003', 'R-9', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 27, 'Reservation requested', 'EQ-1003', 'R-10', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 29, 'Reservation requested', 'EQ-1003', 'R-11', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 31, 'Reservation requested', 'EQ-1003', 'R-12', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 33, 'Reservation requested', 'EQ-1003', 'R-13', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false),
	('M-103', 35, 'Reservation requested', 'EQ-1003', 'R-14', 'Ben asks for Ladder 0 (EQ-1003), Thu, Jan 14, 2027, 2:00 PM to 5:00 PM.', '2027-01-09 19:00:00+00', false);
INSERT INTO public.reminders_sent VALUES
	(1001, 'Reminder: pickup is near', 'R-1');
INSERT INTO public.reservations VALUES
	(1001, 'R-1', 'M-102', 'Book for later', '2027-01-09 19:00:00+00', '2027-01-09 22:00:00+00', '2027-01-09 22:30:00+00', '2027-01-09 19:30:00+00', '2027-01-09 15:00:00+00', '4821', 0, 'Fulfilled', NULL),
	(1003, 'R-1', 'M-101', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', '4822', 0, 'Confirmed', NULL),
	(1003, 'R-2', 'M-102', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Declined', 'slot taken'),
	(1004, 'R-1', 'M-101', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', '4823', 0, 'Confirmed', NULL),
	(1004, 'R-2', 'M-102', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Declined', 'slot taken'),
	(1005, 'R-1', 'M-101', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', '4824', 0, 'Confirmed', NULL),
	(1005, 'R-2', 'M-102', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Declined', 'slot taken'),
	(1006, 'R-1', 'M-101', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', '4825', 0, 'Confirmed', NULL),
	(1006, 'R-2', 'M-102', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Declined', 'slot taken'),
	(1007, 'R-1', 'M-101', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', '4826', 0, 'Confirmed', NULL),
	(1007, 'R-2', 'M-102', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Declined', 'slot taken'),
	(1008, 'R-1', 'M-101', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', '4827', 0, 'Confirmed', NULL),
	(1008, 'R-2', 'M-102', 'Book for later', '2027-01-12 20:00:00+00', '2027-01-12 23:00:00+00', '2027-01-12 23:30:00+00', '2027-01-12 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Declined', 'slot taken'),
	(1003, 'R-3', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-4', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-5', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-6', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-7', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-8', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-9', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-10', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-11', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-12', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-13', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn'),
	(1003, 'R-14', 'M-102', 'Book for later', '2027-01-14 20:00:00+00', '2027-01-14 23:00:00+00', '2027-01-14 23:30:00+00', '2027-01-14 20:30:00+00', '2027-01-10 19:00:00+00', NULL, 0, 'Cancelled', 'withdrawn');
INSERT INTO public.sessions VALUES
	('967becc1e9a6ebe83595292dc872f07df7b9102474ffb1ca21137ab5f8ab5033', 'M-101', '2027-01-22 15:00:00+00'),
	('2f60ba7a4d979d4e1763c7e0120399a0da900c4c74505f45d997272fef62a958', 'M-102', '2027-01-22 15:00:00+00'),
	('fbaa77edbe0b36326a2b142176e3e6967f4165653376079ad910bf45f5c6ec5c', 'M-103', '2027-01-22 15:00:00+00');
SELECT pg_catalog.setval('public.demo_codes', 4827, true);
ALTER TABLE ONLY public.activity
    ADD CONSTRAINT activity_pkey PRIMARY KEY (item_id, id);
ALTER TABLE ONLY public.availability
    ADD CONSTRAINT availability_pkey PRIMARY KEY (item_id, id);
ALTER TABLE ONLY public.checks
    ADD CONSTRAINT checks_pkey PRIMARY KEY (item_id, id);
ALTER TABLE ONLY public.counters
    ADD CONSTRAINT counters_pkey PRIMARY KEY (name);
ALTER TABLE ONLY public.demo_clock
    ADD CONSTRAINT demo_clock_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.first_results
    ADD CONSTRAINT first_results_pkey PRIMARY KEY (item_id, actor, key);
ALTER TABLE ONLY public.issues
    ADD CONSTRAINT issues_pkey PRIMARY KEY (item_id, id);
ALTER TABLE ONLY public.items
    ADD CONSTRAINT items_display_code_key UNIQUE (display_code);
ALTER TABLE ONLY public.items
    ADD CONSTRAINT items_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.listing_keys
    ADD CONSTRAINT listing_keys_pkey PRIMARY KEY (actor, key);
ALTER TABLE ONLY public.loans
    ADD CONSTRAINT loans_item_id_reservation_id_key UNIQUE (item_id, reservation_id);
ALTER TABLE ONLY public.loans
    ADD CONSTRAINT loans_pkey PRIMARY KEY (item_id, id);
ALTER TABLE ONLY public.members
    ADD CONSTRAINT members_email_key UNIQUE (email);
ALTER TABLE ONLY public.members
    ADD CONSTRAINT members_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (member_id, id);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT one_promise_at_a_time EXCLUDE USING gist (item_id WITH =, tstzrange(start, blocked_until) WITH &&) WHERE ((state = ANY (ARRAY['Confirmed'::text, 'Fulfilled'::text]))) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE ONLY public.reminders_sent
    ADD CONSTRAINT reminders_sent_pkey PRIMARY KEY (item_id, type, record);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT reservations_pkey PRIMARY KEY (item_id, id);
ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_pkey PRIMARY KEY (token_hash);
ALTER TABLE ONLY public.sign_in_tries
    ADD CONSTRAINT sign_in_tries_pkey PRIMARY KEY (who);
CREATE INDEX items_by_area ON public.items USING btree (area_folded, id);
CREATE INDEX items_by_owner ON public.items USING btree (owner_id, id);
CREATE INDEX items_by_zone ON public.items USING btree (time_zone);
CREATE INDEX items_to_wake ON public.items USING btree (wake_at) WHERE (wake_at IS NOT NULL);
CREATE UNIQUE INDEX one_open_loan ON public.loans USING btree (item_id) WHERE (closed_at IS NULL);
CREATE INDEX reservations_by_borrower ON public.reservations USING btree (borrower_id, start);
CREATE INDEX reservations_that_block ON public.reservations USING btree (item_id, blocked_until) WHERE (state = ANY (ARRAY['Confirmed'::text, 'Fulfilled'::text]));
ALTER TABLE ONLY public.activity
    ADD CONSTRAINT activity_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.availability
    ADD CONSTRAINT availability_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.checks
    ADD CONSTRAINT checks_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.checks
    ADD CONSTRAINT checks_item_id_loan_id_fkey FOREIGN KEY (item_id, loan_id) REFERENCES public.loans(item_id, id);
ALTER TABLE ONLY public.first_results
    ADD CONSTRAINT first_results_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.issues
    ADD CONSTRAINT issues_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.issues
    ADD CONSTRAINT issues_item_id_loan_id_fkey FOREIGN KEY (item_id, loan_id) REFERENCES public.loans(item_id, id);
ALTER TABLE ONLY public.items
    ADD CONSTRAINT items_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.members(id);
ALTER TABLE ONLY public.listing_keys
    ADD CONSTRAINT listing_keys_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.loans
    ADD CONSTRAINT loans_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.loans
    ADD CONSTRAINT loans_item_id_reservation_id_fkey FOREIGN KEY (item_id, reservation_id) REFERENCES public.reservations(item_id, id);
ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_member_id_fkey FOREIGN KEY (member_id) REFERENCES public.members(id);
ALTER TABLE ONLY public.reminders_sent
    ADD CONSTRAINT reminders_sent_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT reservations_borrower_id_fkey FOREIGN KEY (borrower_id) REFERENCES public.members(id);
ALTER TABLE ONLY public.reservations
    ADD CONSTRAINT reservations_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id);
ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_member_id_fkey FOREIGN KEY (member_id) REFERENCES public.members(id);
