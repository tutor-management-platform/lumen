-- Created by Redgate Data Modeler (https://datamodeler.redgate-platform.com)
-- Last modification date: 2026-07-09 22:05:34.709

-- tables
-- Table:  homework_submission
CREATE TABLE  homework_submission (
    id uuid  NOT NULL,
    workspace_student_id uuid  NOT NULL,
    assignment_id uuid  NOT NULL,
    submitted_at timestamp  NULL,
    status varchar(20)  NOT NULL DEFAULT 'not_submitted',
    feedback text  NULL,
    feedback_at timestamp  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_14 CHECK (( status IN ( 'NOT_SUBMITTED' , 'SUBMITTED_ON_TIME' , 'SUBMITTED_LATE' , 'REVIEWED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT homework_submission_pk PRIMARY KEY (id)
);

-- Table: audit_log
CREATE TABLE audit_log (
    id uuid  NOT NULL,
    user_id uuid  NULL,
    event_type varchar(40)  NOT NULL,
    ip_address varchar(45)  NULL,
    user_agent varchar(512)  NULL,
    metadata jsonb  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT audit_log_pk PRIMARY KEY (id)
);

-- Table: availability_slot
CREATE TABLE availability_slot (
    id uuid  NOT NULL,
    tutor_id uuid  NOT NULL,
    day_of_week smallint  NOT NULL,
    specific_date date  NULL,
    start_time time  NOT NULL,
    end_time time  NOT NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_5 CHECK (( day_of_week BETWEEN 0 AND 6 )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT availability_slot_pk PRIMARY KEY (id)
);

-- Table: calendar_sync
CREATE TABLE calendar_sync (
    id uuid  NOT NULL,
    lesson_id uuid  NOT NULL,
    oauth_connection_id uuid  NOT NULL,
    external_event_id varchar(255)  NOT NULL,
    sync_direction varchar(10)  NOT NULL DEFAULT 'outbound',
    last_synced_at timestamp  NULL,
    CONSTRAINT uq_sync_connection_event UNIQUE (external_event_id) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_13 CHECK (( sync_direction IN ( 'INBOUND' , 'OUTBOUND' , 'BOTH' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT calendar_sync_pk PRIMARY KEY (id)
);

-- Table: homework_assignment
CREATE TABLE homework_assignment (
    id uuid  NOT NULL,
    workspace_id uuid  NOT NULL,
    tutor_id uuid  NOT NULL,
    lesson_id uuid  NULL,
    title varchar(255)  NOT NULL,
    description text  NULL,
    due_date timestamp  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT homework_assignment_pk PRIMARY KEY (id)
);

-- Table: homework_attachment
CREATE TABLE homework_attachment (
    id uuid  NOT NULL,
    assignment_id uuid  NOT NULL,
    s3_object_key varchar(512)  NOT NULL,
    file_name varchar(255)  NOT NULL,
    mime_type varchar(100)  NOT NULL,
    file_size_bytes bigint  NOT NULL,
    uploaded_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT homework_attachment_pk PRIMARY KEY (id)
);

-- Table: homework_submission_file
CREATE TABLE homework_submission_file (
    id uuid  NOT NULL,
    submission_id uuid  NOT NULL,
    s3_object_key varchar(512)  NOT NULL,
    file_name varchar(255)  NOT NULL,
    mime_type varchar(100)  NOT NULL,
    file_size_bytes bigint  NOT NULL,
    CONSTRAINT homework_submission_file_pk PRIMARY KEY (id)
);

-- Table: homework_submission_link
CREATE TABLE homework_submission_link (
    id uuid  NOT NULL,
    submission_id uuid  NOT NULL,
    name varchar(512)  NULL,
    url varchar(2048)  NOT NULL,
    CONSTRAINT homework_submission_file_pk PRIMARY KEY (id)
);

-- Table: invitation
CREATE TABLE invitation (
    id uuid  NOT NULL,
    tutor_id uuid  NOT NULL,
    workspace_id uuid  NULL,
    token varchar(64)  NOT NULL,
    email varchar(255)  NULL,
    status varchar(20)  NOT NULL DEFAULT 'pending',
    expires_at timestamp  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    responded_at timestamp  NULL,
    CONSTRAINT AK_4 UNIQUE (token) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_6 CHECK (( status IN ( 'PENDING' , 'ACCEPTED' , 'DECLINED' , 'EXPIRED' , 'REVOKED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT workspace_invitation_pk PRIMARY KEY (id)
);

-- Table: invoice
CREATE TABLE invoice (
    id uuid  NOT NULL,
    tutor_student_id uuid  NOT NULL,
    invoice_number varchar(50)  NOT NULL,
    issue_date date  NOT NULL,
    due_date date  NULL,
    total_amount numeric(12,2)  NOT NULL,
    currency varchar(3)  NOT NULL DEFAULT 'pln',
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT uq_invoice_number UNIQUE (invoice_number) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_15 CHECK (( status IN ( 'DRAFT' , 'ISSUED' , 'PAID' , 'CANCELLED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT invoice_pk PRIMARY KEY (id)
);

-- Table: invoice_item
CREATE TABLE invoice_item (
    id uuid  NOT NULL,
    invoice_id uuid  NOT NULL,
    lesson_id uuid  NULL,
    description varchar(255)  NOT NULL,
    quantity integer  NOT NULL DEFAULT 1,
    unit_price numeric(12,2)  NOT NULL,
    amount numeric(12,2)  NOT NULL,
    CONSTRAINT invoice_item_pk PRIMARY KEY (id)
);

-- Table: lesson
CREATE TABLE lesson (
    id uuid  NOT NULL,
    workspace_id uuid  NOT NULL,
    series_id uuid  NULL,
    title varchar(255)  NULL,
    meeting_url varchar(512)  NULL,
    description text  NULL,
    lesson_type varchar(20)  NOT NULL DEFAULT 'individual',
    scheduled_start timestamp  NOT NULL,
    duration_minutes integer  NOT NULL,
    status varchar(20)  NOT NULL DEFAULT 'scheduled',
    price_override numeric(12,2)  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_8 CHECK (( lesson_type IN ( 'INDIVIDUAL' , 'GROUP' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_9 CHECK (( status IN ( 'SCHEDULED' , 'COMPLETED' , 'CANCELLED' , 'NO_SHOW' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT lesson_pk PRIMARY KEY (id)
);

-- Table: lesson_note
CREATE TABLE lesson_note (
    id uuid  NOT NULL,
    lesson_id uuid  NOT NULL,
    content text  NOT NULL,
    is_published boolean  NOT NULL DEFAULT false,
    published_at timestamp  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT lesson_note_pk PRIMARY KEY (id)
);

-- Table: lesson_participant
CREATE TABLE lesson_participant (
    lesson_id uuid  NOT NULL,
    workspace_student_id uuid  NOT NULL,
    attendance_status varchar(20)  NOT NULL DEFAULT 'pending',
    billed_amount numeric(12,2)  NULL,
    CONSTRAINT CHECK_10 CHECK (( attendance_status IN ( 'PENDING' , 'PRESENT' , 'ABSENT' , 'NO_SHOW' , 'EXCUSED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT lesson_participant_pk PRIMARY KEY (lesson_id)
);

-- Table: material
CREATE TABLE material (
    id uuid  NOT NULL,
    tutor_user_id uuid  NOT NULL,
    title varchar(255)  NOT NULL,
    description text  NULL,
    s3_object_key varchar(512)  NOT NULL,
    file_name varchar(255)  NOT NULL,
    mime_type varchar(100)  NOT NULL,
    file_size_bytes bigint  NOT NULL,
    uploaded_at timestamp  NOT NULL DEFAULT current_timestamp,
    category_id uuid  NULL,
    CONSTRAINT material_pk PRIMARY KEY (id)
);

-- Table: material_category
CREATE TABLE material_category (
    category_id uuid  NOT NULL,
    tutor_id uuid  NOT NULL,
    name varchar(100)  NOT NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT uq_category_workspace_name UNIQUE (name) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT material_category_pk PRIMARY KEY (category_id)
);

-- Table: notification
CREATE TABLE notification (
    id uuid  NOT NULL,
    recipient_user_id uuid  NOT NULL,
    notification_type varchar(40)  NOT NULL,
    title varchar(255)  NOT NULL,
    body text  NULL,
    is_read boolean  NOT NULL DEFAULT false,
    read_at timestamp  NULL,
    related_entity_type varchar(40)  NULL,
    related_entity_id bigint  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT notification_pk PRIMARY KEY (id)
);

CREATE INDEX idx_notification_recipient on notification (is_read ASC);

-- Table: notification_preference
CREATE TABLE notification_preference (
    id uuid  NOT NULL,
    user_id uuid  NOT NULL,
    notification_type varchar(40)  NOT NULL,
    channel varchar(20)  NOT NULL,
    is_enabled boolean  NOT NULL DEFAULT true,
    CONSTRAINT uq_pref_user_type_channel UNIQUE (notification_type, channel) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_20 CHECK (( channel IN ( 'IN_APP' , 'EMAIL' , 'MESSENGER' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT notification_preference_pk PRIMARY KEY (id)
);

-- Table: oauth_connection
CREATE TABLE oauth_connection (
    id uuid  NOT NULL,
    user_id uuid  NOT NULL,
    provider varchar(20)  NOT NULL DEFAULT 'google',
    provider_account_email varchar(255)  NULL,
    access_token_encrypted text  NOT NULL,
    refresh_token_encrypted text  NULL,
    token_expires_at timestamp  NULL,
    scope varchar(512)  NULL,
    synced_calendar_id varchar(255)  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT uq_oauth_user_provider UNIQUE (provider) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_1 CHECK (( provider IN ( 'GOOGLE' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT oauth_connection_pk PRIMARY KEY (id)
);

-- Table: payment
CREATE TABLE payment (
    id uuid  NOT NULL,
    tutor_student_id uuid  NOT NULL,
    invoice_id uuid  NOT NULL,
    payment_intent_id uuid  NULL,
    amount numeric(12,2)  NOT NULL,
    currency varchar(3)  NOT NULL DEFAULT 'pln',
    payment_date date  NOT NULL,
    method varchar(30)  NOT NULL,
    status varchar(20)  NOT NULL DEFAULT 'completed',
    provider varchar(20)  NULL,
    provider_transaction_id varchar(255)  NULL,
    note text  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_16 CHECK (( method IN ( 'BANK_TRANSFER' , 'CASH' , 'CARD' , 'BLIK' , 'STRIPE' , 'PAYPAL' , 'OTHER' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_17 CHECK (( source IN ( 'MANUAL' , 'ONLINE' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_18 CHECK (( status IN ( 'PENDING' , 'COMPLETED' , 'FAILED' , 'REFUNDED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_19 CHECK (( provider IN ( 'STRIPE' , 'PAYPAL' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT payment_pk PRIMARY KEY (id)
);

-- Table: payment_intent
CREATE TABLE payment_intent (
    id uuid  NOT NULL,
    tutor_student_id uuid  NOT NULL,
    invoice_id uuid  NOT NULL,
    stripe_payment_intent_id varchar(255)  NULL,
    amount numeric(12,2)  NULL,
    currency varchar(3)  NOT NULL DEFAULT current_timestamp,
    status varchar(255)  NOT NULL,
    created_at timestamp  NOT NULL,
    updated_at timestamp  NOT NULL,
    stripe_charge_id varchar(255)  NOT NULL,
    stripe_event_id varchar(255)  NOT NULL,
    CONSTRAINT CHECK_16 CHECK (( method IN ( 'BANK_TRANSFER' , 'CASH' , 'CARD' , 'BLIK' , 'STRIPE' , 'PAYPAL' , 'OTHER' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_17 CHECK (( source IN ( 'MANUAL' , 'ONLINE' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_18 CHECK (( status IN ( 'PENDING' , 'COMPLETED' , 'FAILED' , 'REFUNDED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_19 CHECK (( provider IN ( 'STRIPE' , 'PAYPAL' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT payment_pk PRIMARY KEY (id)
);

-- Table: recurring_series
CREATE TABLE recurring_series (
    id uuid  NOT NULL,
    workspace_id uuid  NOT NULL,
    title varchar(255)  NULL,
    lesson_type varchar(20)  NOT NULL DEFAULT 'group',
    recurrence_rule varchar(255)  NOT NULL,
    start_time time  NOT NULL,
    duration_minutes integer  NOT NULL,
    series_start_date date  NOT NULL,
    series_end_date date  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_7 CHECK (( lesson_type IN ( 'INDIVIDUAL' , 'GROUP' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT recurring_series_pk PRIMARY KEY (id)
);

-- Table: tutor_profile
CREATE TABLE tutor_profile (
    user_id uuid  NOT NULL,
    default_lesson_price numeric(12,2)  NULL,
    currency varchar(3)  NOT NULL DEFAULT 'pln',
    debt_threshold_amount numeric(12,2)  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT tutor_profile_pk PRIMARY KEY (user_id)
);

-- Table: tutor_student
CREATE TABLE tutor_student (
    id uuid  NOT NULL,
    student_id uuid  NOT NULL,
    tutor_id uuid  NOT NULL,
    notes text  NULL,
    custom_lesson_price numeric(12,2)  NULL,
    status varchar(20)  NOT NULL DEFAULT 'active',
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_3 CHECK (( status IN ( 'ACTIVE' , 'ARCHIVED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT tutor_student_pk PRIMARY KEY (id)
);

-- Table: user
CREATE TABLE "user" (
    id uuid  NOT NULL,
    email varchar(255)  NOT NULL,
    password_hash varchar(255)  NOT NULL,
    full_name varchar(150)  NOT NULL,
    phone varchar(30)  NULL,
    photo_url varchar(512)  NULL,
    bio text  NULL,
    role varchar(10)  NOT NULL DEFAULT 'student',
    timezone varchar(50)  NOT NULL DEFAULT 'europe/warsaw',
    locale varchar(10)  NOT NULL DEFAULT 'en',
    ical_feed_token varchar(64)  NULL,
    deactivated_at timestamp  NULL DEFAULT true,
    last_login_at timestamp  NULL,
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT AK_0 UNIQUE (email) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT AK_1 UNIQUE (ical_feed_token) NOT DEFERRABLE  INITIALLY IMMEDIATE,
    CONSTRAINT CHECK_0 CHECK (( role IN ( 'TUTOR' , 'STUDENT' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT app_user_pk PRIMARY KEY (id)
);

-- Table: workspace
CREATE TABLE workspace (
    id uuid  NOT NULL,
    tutor_id uuid  NOT NULL,
    name varchar(150)  NOT NULL,
    description text  NULL,
    lesson_price numeric(12,2)  NULL,
    status varchar(20)  NOT NULL DEFAULT 'active',
    created_at timestamp  NOT NULL DEFAULT current_timestamp,
    updated_at timestamp  NOT NULL DEFAULT current_timestamp,
    CONSTRAINT CHECK_4 CHECK (( status IN ( 'ACTIVE' , 'ARCHIVED' ) )) NOT DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT workspace_pk PRIMARY KEY (id)
);

-- Table: workspace_material
CREATE TABLE workspace_material (
    material_id uuid  NOT NULL,
    workspace_id uuid  NOT NULL,
    CONSTRAINT material_category_assignment_pk PRIMARY KEY (material_id,workspace_id)
);

-- Table: workspace_student
CREATE TABLE workspace_student (
    id uuid  NOT NULL,
    workspace_id uuid  NOT NULL,
    added_at timestamp  NOT NULL DEFAULT current_timestamp,
    tutor_student_id uuid  NOT NULL,
    CONSTRAINT workspace_student_pk PRIMARY KEY (id)
);

-- foreign keys
-- Reference:  homework_submission_workspace_student (table:  homework_submission)
ALTER TABLE  homework_submission ADD CONSTRAINT  homework_submission_workspace_student
    FOREIGN KEY (workspace_student_id)
    REFERENCES workspace_student (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_Copy_of_calendar_sync_lesson (table: calendar_sync)
ALTER TABLE calendar_sync ADD CONSTRAINT Copy_of_Copy_of_calendar_sync_lesson
    FOREIGN KEY (lesson_id)
    REFERENCES lesson (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_Copy_of_fk_item_invoice (table: invoice_item)
ALTER TABLE invoice_item ADD CONSTRAINT Copy_of_Copy_of_fk_item_invoice
    FOREIGN KEY (invoice_id)
    REFERENCES invoice (id)
    ON DELETE  CASCADE  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_Copy_of_fk_payment_invoice (table: payment)
ALTER TABLE payment ADD CONSTRAINT Copy_of_Copy_of_fk_payment_invoice
    FOREIGN KEY (invoice_id)
    REFERENCES invoice (id)
    ON DELETE  SET NULL  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_Copy_of_recurring_series_workspace (table: recurring_series)
ALTER TABLE recurring_series ADD CONSTRAINT Copy_of_Copy_of_recurring_series_workspace
    FOREIGN KEY (workspace_id)
    REFERENCES workspace (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_audit_log_user (table: audit_log)
ALTER TABLE audit_log ADD CONSTRAINT Copy_of_audit_log_user
    FOREIGN KEY (user_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_availability_slot_user (table: availability_slot)
ALTER TABLE availability_slot ADD CONSTRAINT Copy_of_availability_slot_user
    FOREIGN KEY (tutor_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_calendar_sync_oauth_connection (table: calendar_sync)
ALTER TABLE calendar_sync ADD CONSTRAINT Copy_of_calendar_sync_oauth_connection
    FOREIGN KEY (oauth_connection_id)
    REFERENCES oauth_connection (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_homework_assignment_user (table: homework_assignment)
ALTER TABLE homework_assignment ADD CONSTRAINT Copy_of_homework_assignment_user
    FOREIGN KEY (tutor_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_homework_assignment_workspace (table: homework_assignment)
ALTER TABLE homework_assignment ADD CONSTRAINT Copy_of_homework_assignment_workspace
    FOREIGN KEY (workspace_id)
    REFERENCES workspace (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_homework_attachment_homework_assignment (table: homework_attachment)
ALTER TABLE homework_attachment ADD CONSTRAINT Copy_of_homework_attachment_homework_assignment
    FOREIGN KEY (assignment_id)
    REFERENCES homework_assignment (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_homework_submission_file_homework_submission (table: homework_submission_file)
ALTER TABLE homework_submission_file ADD CONSTRAINT Copy_of_homework_submission_file_homework_submission
    FOREIGN KEY (submission_id)
    REFERENCES  homework_submission (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_homework_submission_homework_assignment (table:  homework_submission)
ALTER TABLE  homework_submission ADD CONSTRAINT Copy_of_homework_submission_homework_assignment
    FOREIGN KEY (assignment_id)
    REFERENCES homework_assignment (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_homework_submission_link_homework_submission (table: homework_submission_link)
ALTER TABLE homework_submission_link ADD CONSTRAINT Copy_of_homework_submission_link_homework_submission
    FOREIGN KEY (submission_id)
    REFERENCES  homework_submission (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_lesson_note_lesson (table: lesson_note)
ALTER TABLE lesson_note ADD CONSTRAINT Copy_of_lesson_note_lesson
    FOREIGN KEY (lesson_id)
    REFERENCES lesson (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_lesson_participant_lesson (table: lesson_participant)
ALTER TABLE lesson_participant ADD CONSTRAINT Copy_of_lesson_participant_lesson
    FOREIGN KEY (lesson_id)
    REFERENCES lesson (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_lesson_recurring_series (table: lesson)
ALTER TABLE lesson ADD CONSTRAINT Copy_of_lesson_recurring_series
    FOREIGN KEY (series_id)
    REFERENCES recurring_series (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_lesson_workspace (table: lesson)
ALTER TABLE lesson ADD CONSTRAINT Copy_of_lesson_workspace
    FOREIGN KEY (workspace_id)
    REFERENCES workspace (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_material_category_user (table: material_category)
ALTER TABLE material_category ADD CONSTRAINT Copy_of_material_category_user
    FOREIGN KEY (tutor_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_material_material_category (table: material)
ALTER TABLE material ADD CONSTRAINT Copy_of_material_material_category
    FOREIGN KEY (category_id)
    REFERENCES material_category (category_id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_material_user (table: material)
ALTER TABLE material ADD CONSTRAINT Copy_of_material_user
    FOREIGN KEY (tutor_user_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_notification_preference_user (table: notification_preference)
ALTER TABLE notification_preference ADD CONSTRAINT Copy_of_notification_preference_user
    FOREIGN KEY (user_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_notification_user (table: notification)
ALTER TABLE notification ADD CONSTRAINT Copy_of_notification_user
    FOREIGN KEY (recipient_user_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_oauth_connection_user (table: oauth_connection)
ALTER TABLE oauth_connection ADD CONSTRAINT Copy_of_oauth_connection_user
    FOREIGN KEY (user_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_payment_intent_invoice (table: payment_intent)
ALTER TABLE payment_intent ADD CONSTRAINT Copy_of_payment_intent_invoice
    FOREIGN KEY (invoice_id)
    REFERENCES invoice (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_tutor_profile_app_user (table: tutor_profile)
ALTER TABLE tutor_profile ADD CONSTRAINT Copy_of_tutor_profile_app_user
    FOREIGN KEY (user_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_tutor_student_user_stud (table: tutor_student)
ALTER TABLE tutor_student ADD CONSTRAINT Copy_of_tutor_student_user_stud
    FOREIGN KEY (student_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_tutor_student_user_tutor (table: tutor_student)
ALTER TABLE tutor_student ADD CONSTRAINT Copy_of_tutor_student_user_tutor
    FOREIGN KEY (tutor_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_workspace_invitation_user_tutor (table: invitation)
ALTER TABLE invitation ADD CONSTRAINT Copy_of_workspace_invitation_user_tutor
    FOREIGN KEY (tutor_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_workspace_invitation_workspace (table: invitation)
ALTER TABLE invitation ADD CONSTRAINT Copy_of_workspace_invitation_workspace
    FOREIGN KEY (workspace_id)
    REFERENCES workspace (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_workspace_material_material (table: workspace_material)
ALTER TABLE workspace_material ADD CONSTRAINT Copy_of_workspace_material_material
    FOREIGN KEY (material_id)
    REFERENCES material (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_workspace_material_workspace (table: workspace_material)
ALTER TABLE workspace_material ADD CONSTRAINT Copy_of_workspace_material_workspace
    FOREIGN KEY (workspace_id)
    REFERENCES workspace (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_workspace_student_workspace (table: workspace_student)
ALTER TABLE workspace_student ADD CONSTRAINT Copy_of_workspace_student_workspace
    FOREIGN KEY (workspace_id)
    REFERENCES workspace (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: Copy_of_workspace_user (table: workspace)
ALTER TABLE workspace ADD CONSTRAINT Copy_of_workspace_user
    FOREIGN KEY (tutor_id)
    REFERENCES "user" (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: homework_assignment_lesson (table: homework_assignment)
ALTER TABLE homework_assignment ADD CONSTRAINT homework_assignment_lesson
    FOREIGN KEY (lesson_id)
    REFERENCES lesson (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: invoice_tutor_student (table: invoice)
ALTER TABLE invoice ADD CONSTRAINT invoice_tutor_student
    FOREIGN KEY (tutor_student_id)
    REFERENCES tutor_student (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: lesson_participant_workspace_student (table: lesson_participant)
ALTER TABLE lesson_participant ADD CONSTRAINT lesson_participant_workspace_student
    FOREIGN KEY (workspace_student_id)
    REFERENCES workspace_student (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: payment_intent_tutor_student (table: payment_intent)
ALTER TABLE payment_intent ADD CONSTRAINT payment_intent_tutor_student
    FOREIGN KEY (tutor_student_id)
    REFERENCES tutor_student (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: payment_payment_intent (table: payment)
ALTER TABLE payment ADD CONSTRAINT payment_payment_intent
    FOREIGN KEY (payment_intent_id)
    REFERENCES payment_intent (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: payment_tutor_student (table: payment)
ALTER TABLE payment ADD CONSTRAINT payment_tutor_student
    FOREIGN KEY (tutor_student_id)
    REFERENCES tutor_student (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- Reference: workspace_student_tutor_student (table: workspace_student)
ALTER TABLE workspace_student ADD CONSTRAINT workspace_student_tutor_student
    FOREIGN KEY (tutor_student_id)
    REFERENCES tutor_student (id)  
    NOT DEFERRABLE 
    INITIALLY IMMEDIATE
;

-- End of file.

