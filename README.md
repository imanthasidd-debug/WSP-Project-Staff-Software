# WSP Project Staff Management System (NWSDB)

A Windows desktop program for the National Water Supply & Drainage Board. HR and project offices use it to manage
the contract staff of water supply projects:

- **Staff register.** One record per staff member: contract history, documents, the letters issued, and a full
  change history. It is imported from the Excel staff list and can be updated by importing again.
- **Contract extensions.** Prepare → submit → recommend → approve → issue the letter. The steps are done by
  officers of the right authority level, and nobody approves their own request. The Project Director's request is
  typed in with their letter No. and date, and the scanned letter is saved in the staff member's file. Each request
  is checked against the age limit, the project closing date, Cabinet decisions and the approved cadre.
- **Cabinet decisions and MSD / DMS circulars.** Each is kept with its scanned document and the projects it applies
  to. The approved cadre is compared with the staff actually in post.
- **Circular texts.** The full text of MSD Circular 02/2026 (project staff) and Public Administration Circular
  10/2025 (2025 salary revision, salary codes and scales) is built in. Search it, filter it by topic, read any
  section, or open the scanned original.
- **Letters.** The office's appointment letter, contract extension letter, certificate of service, end of service
  letter, release letter and gratuity particulars form are built in, worded exactly as the office's own letters, in
  Sinhala or English as the office issues them, on the WSP / NWSDB letter head. The program does not translate:
  Sinhala names and designations are typed by the office. Every letter can be previewed or saved as a PDF, also on
  PCs without Word or with an old one. Letters are numbered and kept in a register; a letter issued by mistake can
  be deleted.
- **New appointments.** Entered with the first contract period, then the appointment letter.
- **Notifications.** Requests waiting for you, contracts expiring, the age limit, projects closing, and new
  Cabinet decisions or circulars.
- **Reports.** Excel files: staff lists, contracts ending, the extension schedule for approval, project and
  cadre summaries, data to correct, the letters register and the audit log.
- **Five authority levels.** From Viewer to System Administrator, with an audit log of every change and every
  view of personal data.

The program is in [`WSPStaff/`](WSPStaff). How to install and use it is in **[WSPStaff/README.md](WSPStaff/README.md)**.

## Download

Every push is built on GitHub Actions ("Build Windows installer"). Open the latest run under the **Actions** tab
and download the **WSP-Project-Staff-Setup** artifact. It contains `WSP Project Staff Setup x.y.z.exe` and its
SHA-256 checksum.

## Data privacy

Real staff lists contain personal data (NIC numbers and dates of birth). They must **not** be committed to this
repository, and `.gitignore` blocks the usual file names. Use `WSPStaff/samples/Sample staff list.xlsx` (made-up
people, created by `WSPStaff/tools/make_sample_data.py`) for testing and demonstrations.
