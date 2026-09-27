# Architecture Plan — Tutoring Management Platform

## High-Level Architecture

Modular monolith. Single deployable Spring Boot application. Modules communicate through in-process method calls and domain events. Each module owns its database tables and exposes a public API (Java interfaces) to other modules. Direct table access across module boundaries is prohibited.

```
┌─────────────────────────────────────────────────────┐
│                   Spring Boot App                   │
│                                                     │
│  ┌──────────┐ ┌───────────┐ ┌────────────┐         │
│  │ identity │ │ workspace │ │ scheduling │         │
│  └──────────┘ └───────────┘ └────────────┘         │
│  ┌──────────┐ ┌──────────┐  ┌────────────┐         │
│  │materials │ │ homework │  │  finance   │         │
│  └──────────┘ └──────────┘  └────────────┘         │
│  ┌──────────────────┐                               │
│  │   notification   │                               │
│  └──────────────────┘                               │
│                                                     │
│  ── cross-cutting ──────────────────────────────    │
│  audit (AOP) │ storage (S3) │ shared kernel         │
└─────────────────────────────────────────────────────┘
```

## Module Dependencies

```
identity       ← all modules depend on it (current user, auth context)
workspace      ← scheduling, materials, homework (workspace ownership)
scheduling     ← finance (lessons → pricing → balance)
all modules    → notification (publish domain events)
```

No circular dependencies. notification module only listens, never called by others directly.

## Module Responsibilities

| Module | Owns | Key Operations |
|--------|------|----------------|
| identity | user, tutor_profile, oauth_connection | register, login, password reset, profile CRUD, OAuth flow, MFA |
| workspace | workspace, workspace_student, tutor_student, invitation | workspace CRUD, student directory, invitations, membership |
| scheduling | lesson, lesson_participant, lesson_note, recurring_series, availability_slot, calendar_sync | lesson CRUD, recurring expansion, conflict detection, booking, availability, Google Calendar sync |
| materials | material, material_category, workspace_material | upload, categorize, distribute via workspaces |
| homework | homework_assignment, homework_attachment, homework_submission, homework_submission_file, homework_submission_link | create assignments, submit, review, feedback |
| finance | payment, payment_intent, invoice, invoice_item | manual/online payments, balance calculation, invoicing, Stripe integration |
| notification | notification, notification_preference | in-app + email delivery, preference management |

## Cross-Cutting

- **audit** — AOP aspect intercepting security events → `audit_log` table. Not a business module.
- **storage** — S3 client shared by materials, homework, finance (invoice PDF). Thin wrapper around AWS SDK.
- **shared** — common value objects (Money, Email, UserId), base entities, pagination, error handling.

---

## Clean Architecture Layers (per module)

```
web/           → controllers, request/response mapping
application/   → use cases, DTOs, port interfaces
domain/        → entities, value objects, repository interfaces, domain services
infrastructure/→ jOOQ repos, external API clients, adapters
```

Rules:
- domain has zero dependencies on other layers
- application depends only on domain
- infrastructure implements domain + application ports
- web calls application use cases only
- cross-module calls go through port interfaces (never direct class imports)

## Inter-Module Communication

- **Synchronous**: port interfaces in `application/port/`. Module A defines `WorkspacePort`, module B's infrastructure implements it.
- **Async events**: Spring `ApplicationEventPublisher` for notifications. Modules publish domain events (`LessonCreatedEvent`, `PaymentRecordedEvent`), notification module subscribes.

## Config & Resources

```
src/main/resources/
├── application.yml
├── application-dev.yml
├── application-prod.yml
├── db/migration/              # Flyway migrations
│   ├── V001__create_user.sql
│   ├── V002__create_workspace.sql
│   └── ...
└── templates/
    └── email/                 # email templates
        ├── invitation.html
        ├── lesson-reminder.html
        └── payment-received.html
```
