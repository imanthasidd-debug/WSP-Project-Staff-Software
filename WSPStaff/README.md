# WSP Project Staff Management System – user guide

A Windows program for the HR / establishment staff of NWSDB water supply projects. It keeps one record for each
project staff member and handles their contracts. It covers:

- extension requests, which go through submit → recommend → approve
- Cabinet decisions on each project's period
- the cadre approved by MSD / DMS
- the circulars that apply, with the full text of MSD Circular 02/2026 and PA Circular 10/2025 to search
- the letters issued to each staff member

Each user signs in with their own name and password. What they can do depends on their **authority level**.

The program opens on **My work**: the requests waiting for you, the letters to issue, the contracts ending with no
extension started, the records to complete and what is coming up, each with the buttons to finish it. Most boxes
are drop-down lists or are filled in by the program, so little has to be typed. The program does **not** translate
into Sinhala: Sinhala names, designations and places are typed by the office once (or filled from a checked list
of names) and then used in every letter.

Every window fits the screen, also on a small laptop: a window taller than the screen scrolls, and its buttons
stay in view. The program has a "liquid glass" look – frosted panels over a soft coloured background – in light
and dark mode.

---

## 1. Installing

1. Get `WSP Project Staff Setup x.y.z.exe` (named `WSP-Project-Staff-Setup-x.y.z.exe` on the Releases page).
   See section 12 for where the build comes from.
2. Double-click it. **No administrator rights are needed.** The program installs for the signed-in Windows user
   in `%LOCALAPPDATA%\Programs\NWSDB\WSP Project Staff`.
3. Windows may show **"Windows protected your PC"**. This appears because the build is not code-signed yet.
   Click **More info → Run anyway**. NWSDB IT can remove this message by signing the build (section 12).

Requirements: Windows 10 or 11, 64-bit. Microsoft Word is **not** needed for letters: the program makes them into
PDFs itself, and they can be printed from the PDF. To change a letter in Word, use **Word 2013 or later**; Word
2010 and older do not show Sinhala correctly (see *Sinhala on every PC* in section 7).

**IT deployment.** A silent install does not start the program:
```
"WSP Project Staff Setup x.y.z.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

**Checking a PC after installing.** Run:
```
"WSP Project Staff.exe" --selftest "%TEMP%\wspstaff-selftest.txt"
```
It takes about a minute and nothing appears on screen. When it finishes, open the report file. The last line
should read `RESULT: PASSED`.

## 2. First start

1. On the first start the program creates an empty database and asks you to create the **System Administrator**
   (level 5) account. Keep this password safe.
2. Go to **Data & Settings → Data & backups → Import Excel staff list…** and choose the staff list, for example
   the `EmployeeDetails.xlsx` export.
   - The program shows what it will do before it changes anything: new staff, changed staff, new projects
     (cost centres), the corrections it made and the rows that still need checking.
   - Mistakes in the sheet are corrected as it is read (see *Corrections made* in the list), for example:
     - a title typed in the name (`Mr. H.M.K.Perera` → `H.M.K. Perera`, title Mr.)
     - initials written without dots, or a few names in small letters when the rest are in capitals
       (`HS PERERA` → `H.S. PERERA`, `EA Kumari` → `E.A. KUMARI`) – the dots are what the letters and
       the Sinhala names need
     - NIC numbers that Excel turned into numbers or that lost their V, and the NIC and date of birth typed in each
       other's columns; an NIC with one digit too many or two digits swapped, when only one reading agrees with the
       date of birth
     - a date of birth that does not match the NIC (day and month swapped, the year typed as 1987 for 1978, or
       another date: the NIC's is used); a date of birth that is not possible (under 16) is left empty
     - dates typed as text (`05/01/23`, `5th Jan 2023`), Excel day numbers, and `N/A`, `-`, `nil` in empty cells
     - salaries typed as `Rs. 52,000/=`, mobile numbers that lost their 0, capital letters in e-mail addresses
     - short forms and different spellings of the same designation, work place or cost centre
       (`Engineering Asst. (Civil)`, `ENGINEERING ASSISTANT (CIVIL)` → `Engineering Assistant (Civil)`)
     - work places written in different ways within a cost centre (`RSC(N)`, `RSc(North)` → `RSC (North)`,
       `KNPIWP` → `KNPIWSP`), words typed wrongly in work places and cost centre names (`Intergrated`,
       `Coporate`, `Wesrern`, `Thambuttegama` against the cost centre's `Thambuthegama`) and missing spaces around
       brackets; places that differ only in a number (Phase I and Phase II) are kept apart
     - a missing appointment or duty report date (the other is used, unless the column is empty for everyone), and
       a missing PMU / O&M or contract end date (taken from the other staff of the same cost centre when nearly all
       of them have the same); a missing appointment basis when every other row of the sheet has the same
     - the same staff member typed twice (the rows are merged); an Employee No. given to two different people
       is left empty for the second one, so both can be imported, and shown under *To check*
   - **Save corrected copy…** writes a corrected Excel file next to the original: each changed cell is yellow and
     its note shows what it held before; two new columns list the corrections and what still needs checking; rows
     typed twice are moved to a sheet of their own. The original file is not changed.
   - Apply the import. It can be run again later with a newer list. The program matches staff by Employee No.,
     then by NIC, then by name and designation, and updates only what changed.
3. Go to **Data & Settings → Users & access** and create an account for each officer, with the right level. A
   user can be limited to some projects.
4. Go to **Data & Settings → Rules** and check the age limit, the warning periods and the default extension
   length.
5. Go to **Data & Settings → Letters** and check the letter head, the signing officer (in English and Sinhala),
   the General Manager (Sinhala) and the letter number prefix.
6. Type the Sinhala names and designations. The program does not translate: what you type is used exactly as
   typed. Click **Type Sinhala details** in **My work → Records to complete** for one list of the designations and
   one of the names of the staff who have none.
   - A designation is typed once for everyone with it. A Sinhala designation already typed for other staff with
     the same designation is shown **light blue**, to check.
   - Tick **Show every active staff member** to check or correct Sinhala already saved (also Sinhala written by
     versions before 1.3.0, which translated by machine). Each different Sinhala saved for a designation is a row
     of its own, so correcting one does not change the others.
   - The project names in Sinhala are typed in the project's record; the region, the office and the like are typed
     in the letter and offered again for the next letter.
7. Or fill the Sinhala names from a list. Go to **Data & Settings → Import from Excel → Sinhala names and
   designations…** and click **Fill from a list…**. Choose an Excel file with the columns **Emp. No.**, **Name**
   and **Name in Sinhala** (and, if you like, **Designation** and **Designation in Sinhala**).
   - Staff are matched by their Emp. No. (by their English name when the list has no numbers).
   - Only empty Sinhala names and designations are filled. A Sinhala name already in the program is never
     replaced.
   - What the list filled is shown **light blue**, to check. Double-click a name to correct it, then click
     **Save all**. Nothing is saved until then.
   - A name can also be corrected later, at any time, in the staff member's record or in this window (tick
     **Show every active staff member**), and a letter's text can be corrected in the letter before it is sent.
   - The staff list import also reads a **Name in Sinhala** column, if there is one. It only fills staff who have
     no Sinhala name yet.

`samples/Sample staff list.xlsx` is a made-up list with the same columns as the real one. You can use it to try
the program.

### My work

The start page lists what needs doing now, with the buttons to do it:
- **Unfinished work** – letters and staff records you started and did not finish (see *Nothing you type is lost*
  below). **Continue** opens it again; **Discard** throws away what was typed (it asks first).
- **Waiting for your action** – extension requests at your step, and your drafts and returned requests.
- **Letters to issue** – approved extensions; staff who have left (end of service letter, then release letter, and
  the gratuity form when they have five or more completed years); new appointments without an appointment letter.
  **Not needed** removes a line that does not apply. After a letter is issued from this list, the program offers
  the next one.
- **Contracts ending – extension not started** – select one or several and click **Prepare extension**.
  **Not extending** removes staff who are leaving.
- **Records to complete** – missing NIC, dates, Sinhala text and the like. It also lists staff whose *Present
  salary* is lower than the salary of the extended contract now in force, because letters use the present salary.
  The program does not change a salary by itself.
- **Coming up** – staff near the age limit and projects near their closing date.

Type a name, Employee No. or NIC in the box at the top to open a staff member's record.

**At a glance**, at the foot of the menu on the left, gives a few figures: active staff, contracts expired, ending
in 30 and 90 days, requests waiting for you and letters to issue. Click a figure to open its list. The figures
are hidden when the menu is narrowed.

### Working in the windows

- **Boxes to fill in.** Every window shows which boxes still need you:
  - **Amber** box and label: required and still empty. The label of a box that is always required ends in `*`.
  - **Light blue** box: the program filled it in (for example a Sinhala designation typed earlier for other staff,
    a value typed in an earlier letter, or an amount worked out for a letter). Check it; it turns white once you
    change it.
  - **The strip above the buttons** lists what is still to fill in and what to check. Click a name in it to go
    straight to that box, even on another tab or further down the window. When nothing is missing it says
    **Everything needed is filled in**.
  - If you click **Save** (or **Issue letter**) with a required box empty, the program says which boxes are
    missing and takes you to the first one.
- **Mouse wheel.** Turning the wheel scrolls the page, also when the pointer is over a drop-down list, a date or a
  number: their values change only when you click them (or use the keyboard), so a value cannot change by
  accident while you scroll a form.
- **Calendars.** Each date box has a calendar. It opens below the box (above it near the bottom of the screen) and
  always fits on the screen.
- **Tables.** Columns are sized to their contents, and long headings wrap onto two lines. Point at a cell that is
  cut short to see the whole text. Right-click a heading to show or hide columns, or to fit the columns to their
  contents again; drag a heading's edge to change its width.
- **Typing in Sinhala.** Type in any box with the Sinhala keyboards that come with Windows (**Sinhala** and
  **Sinhala - Wij 9**) or with a Sinhala typing program (Singlish / phonetic or Wijesekara helpers): the text comes
  out as it does in Word. Typing programs send each letter as a "Unicode key"; the program now takes the letter
  itself, so letters are no longer repeated (ශශශශ…) or mixed up. Drop-down boxes you can type in (designation,
  work place, Sinhala designation and the like) list the earlier answers that contain what you type **under** the
  box; click one to use it. They never fill in or select text while you type, so a typing program's Backspace
  removes its own letter. Sinhala is shown in Nirmala UI, the Sinhala font of the letters.
- **Keys.** Ctrl+F search, Ctrl+N new, Ctrl+S save in a window, Enter open the selected row, Esc close, F5 refresh,
  Ctrl+1 to Ctrl+8 the pages on the left.
- **Small screens.** The tool bars wrap onto a second line rather than widening the window, so the program fits
  a laptop screen.

### Nothing you type is lost

- **Letters, staff records and extension requests are kept as you type.** A few seconds after you type in one of
  these windows, what you typed is saved as a draft in the database. If the window is closed, the program stops or the PC
  switches off, nothing is lost: open the same letter for the same staff member (or the same record) again, or
  click it under **Unfinished work** on My work, and the program asks **Put it back?**. The draft is removed when
  the letter is issued or the record is saved. Each officer sees only their own drafts.
- **Closing a letter that was not issued** asks: **Keep working**, **Discard what I typed** or
  **Close – keep the draft**.
- **Closing a staff record with changes not saved** asks whether to save them first.
- **Two officers in the same record.** When another officer changed or deleted a record while you had it open, the
  program says so and does not write over their work.
- **One change is saved whole or not at all.** If the PC or the network fails in the middle of a change (for example
  approving a request), the database is left as it was before it.
- **Every other window** (users, contracts, cadre, document details, Sinhala details, letter formats, several
  extensions at once) asks **Close without saving?** when something was typed and not saved.
- **Data & Settings.** The rules and the letter head and signature are not reset while you are changing them,
  also when another officer changes something meanwhile. Closing the program, signing out or opening another
  database with changes not saved there asks first.

### Points to check after importing the real list

- **Contract end date.** The list has no separate contract end date. `ExpecteProjectClosingDate` is used as the
  present contract end, and it also gives the project its closing date. The project is marked
  *"Staff list import – please confirm"* until a Cabinet decision is entered.
  - To find these projects: **Projects & Cadre → Closing date to confirm**.
- **Data to correct.** Missing or mismatched NIC / date of birth, NIC numbers that cannot be valid, and staff
  with no end date or no Employee No. are listed in **Reports → Data to correct**. Each line names the item to
  fix.

## 3. Sharing one database among several officers

The database is a single file, `WSP Staff.db`. Next to it are three folders:
- `WSP Staff Documents`
- `WSP Staff Backups`
- `WSP Staff Letter Templates`

To work as a team:

1. On one PC go to **Data & Settings → Data & backups → Move to a shared folder…**. Choose a folder on the office
   file server, for example `\\hro-server\WSP Staff\`, that all the officers can read and write.
2. On every other PC go to **Data & Settings → Open another database…** and choose that `WSP Staff.db`.

Several officers can have the program open at the same time:
- Changes made by others appear within a few seconds.
- If two people edit the same record, the second one is warned and their own entries are kept.

If the server cannot be reached at start-up, the program says so and opens the database on this PC for now.
Once the network is back, choose the shared database again in **Data & Settings**.

> Keep the database on a normal Windows file share. Do not use OneDrive, Google Drive or Dropbox sync folders:
> they can corrupt a database that is being written to.

## 4. Authority levels

| Level | Typical officer | Can |
|---|---|---|
| 1 Viewer | Anyone who only needs to look | View staff, projects, approvals and circulars. NIC and date of birth are partly hidden. |
| 2 Data Entry Officer | HR subject officer | Add and update staff and projects, record Cabinet decisions and circulars, attach documents, import Excel, prepare and submit extension requests, issue letters and delete the letters they issued |
| 3 Recommending Officer | Project Director / HR Manager | All of level 2, plus recommend, not recommend, or return requests; a request they submit themselves counts as their recommendation |
| 4 Approving Officer | Addl. GM / DGM (HR) | All of level 3, plus approve, reject or return; manage letter formats and their wording; delete any letter; see the audit log |
| 5 System Administrator | HR system administrator | Everything, plus users, rules, database, backups and deleting records |

**Separation of duties** is on by default. Nobody can approve a request that they prepared or recommended. The
setting is under **Rules**.

A request a **Project Director** (level 3) submits goes straight to the approving officer, recommended by them:
their own request is their recommendation (another officer still approves it). Until it is decided, the Project
Director, the officer who prepared it or an approving officer can withdraw it with **Cancel request**. To send
these requests for a separate recommendation too, untick *A request a Project Director submits counts as their
recommendation* under **Rules**.

Every addition, change, approval, export and deletion is written to the **audit log**. So is every time someone
views a personal record.

## 5. Contract extensions

Most extension requests come from the **Project Director**, by letter. In the request window, the **Request**
section keeps it:
- **Requested by** (the Project Director of the staff member's project is first in the list), **Their letter No.**
  and **Letter date**;
- **Request** – type the request as it is in the letter;
- **Attach scanned letter…** – the scanned letter (PDF or picture) is saved in the staff member's documents (the
  **Documents** tab of the staff record, as *Extension request letter*) and linked to the request; **Open** shows
  it. It can be attached or replaced until the request is decided, not after.

A Project Director with their own sign-in can also enter the request themselves (see section 4).

1. **Extensions → New extensions** lists the active staff whose contracts end soon and who have no request yet.
   - Choose the people and the new period: suggested, a fixed number of months, or the same dates for all.
   - You can prepare them as drafts, or prepare and submit them in one step. A group of requests gets a batch
     reference.
2. Before a request is submitted, the program checks it against the rules:
   - age limit
   - project closing date
   - whether a Cabinet decision covers the period
   - the approved cadre
   - a gap or overlap with the present contract

   Errors stop the request. Warnings must be acknowledged, and they are kept with the request.
3. The **Recommending Officer** sees the request under *My queue*. They can recommend it, not recommend it,
   or return it with remarks.
4. The **Approving Officer** approves, rejects or returns it. They may approve a shorter period.
   - On approval, the new period is added to the staff member's contract history.
   - The request is decided as it is on the screen: if someone changed it meanwhile, the program shows the change
     first.
5. Prepare the **extension letter** from the request. The program numbers it, saves a copy in the staff member's
   documents and marks the request *Letter issued*.

**Extensions** shows who asked for each request in the *Requested by* column (and *Request letter No.*, which
can be shown by right-clicking a column heading).

The justification need not be typed: **Usual reasons** adds the common reasons (work in progress, supervision of
contracts, no replacement, and so on), and the reasons written for earlier requests are in the list too.

**Reports → Extension schedule** produces the schedule for a batch, with signature blocks, as an Excel file to
put up for approval.

## 6. New appointments

Click **Staff → New appointment** and enter the details.
- The NIC fills in the date of birth and gender.
- Choosing the designation fills in the salary scale and salary used for others with that designation, and the
  project fills in its usual work place. The salary scale list also has the PA circular 10/2025 codes.
- Enter the first contract period. The program suggests an end date within the project closing date and the age
  limit.
- Tick **Prepare the appointment letter after saving** to go straight to the letter.

## 7. Letters and letter formats

**Letters → New letter.** Choose the type:

| Type | Format | Language |
|---|---|---|
| Appointment letter (කොන්ත්‍රාත් පදනම මත … තනතුරකට පත් කිරීම) | Office format, on the letter head, with the acceptance slip | Sinhala |
| Contract extension letter | Office format (O&M staff) | Sinhala |
| Service certificate ("To whom it may concern – certificate of service") | Office format, on the letter head | English |
| End of service letter (ව්‍යාපෘති කොන්ත්‍රාත් සේවය අවසන් කිරීම) | Office format, on the letter head | Sinhala |
| Release letter (sent after the end of service letter) | Office format, on the letter head | Sinhala |
| Gratuity particulars ("Particulars for the award of a gratuity under Act No. 12 of 1983") | Office form, two pages | English |

All six are the office's own formats, built into the program. Only letter types the office has given a format
for are offered. Letters issued earlier as *Foreign travel approval* or *Other letter* stay in the **Letters
register** and can still be opened.

Then choose the staff member. The program fills in everything it knows from the staff record, the contracts, the
project, its Cabinet decision and the letter settings. Anything it does not know becomes a box for you to fill in.
Until a staff member is chosen, only **Staff member** is marked. After that:
- the boxes still to fill in for this letter are **amber**, and those the program filled in for you to check
  are **light blue**;
- each group's heading counts them, for example *To fill in for this letter – 2 to fill in*;
- the strip above the buttons lists them; click a name to go to the box.

Boxes marked *(optional)* may stay empty. If you issue the letter with an amber box empty, the program asks first,
because an empty box prints as "……………………"; choose **Fill them in** to go back to the first one.
Check the letter with one of these buttons:
- **Preview PDF** shows the filled-in letter as a PDF, to check it or print it.
- **Save as PDF…** saves that PDF, for example to e-mail it.
- **Open in Word** opens the filled-in letter in Word, for a one-off change.

Then click **Issue letter**. The program then:
- gives the letter the next number, for example `WSP/HRO/EXT/2026/0001`
- saves it in the staff member's documents
- adds it to the **Letters register**

The program works out:
- **Appointment letter:** the salutation from the title (මහත්මයාණෙනි / මහත්මියනි / මෙනවියනි) and the contract
  period in Sinhala from the first contract (වසරක, මාස හයක, වසර දෙකක …). Type the month of the interview and the
  project office's address in Sinhala (where to report); the address is offered again for the next appointment to
  the same project.
- **Gratuity particulars:** the total monthly salary (consolidated salary, cost of living allowance and any other
  allowances), the completed years of service from the date of appointment to the date the service ended (12
  months make a year; for example "Twelve (12) Years"), the gratuity for each year (half the monthly total), the
  gross amount (for each year × years) and the net amount (gross less any deduction). Change any value and the
  ones worked out from it follow. The window warns when the service is under five completed years, as a gratuity
  is due only after five. The cost of living allowance is taken from **Data & Settings → Letters**; the bank
  details are typed once and offered again. The form is listed in **My work → Letters to issue** for staff who
  have left with five or more completed years.
- **Extension letter:** the appointment letter's number and date (from the first contract record), the present
  contract's end (the day before the new period starts), the new period and the salary.
- **End of service and release letters:** the date the service ended (the staff member's status date) and the last
  day of service (the working day before it). The release letter quotes the date of the end of service letter.
- **Service certificate:** the period of service, the project with its dates (add any earlier projects in the box),
  and the cause of leaving (from the staff member's status).

A letter already issued can be seen or saved as a PDF too: select it in the **Letters register** (or in the staff
member's **Letters** tab) and click **View PDF** or **Save as PDF…**.

**Deleting a letter.** A letter issued by mistake can be deleted: select it in the **Letters register** (or the
staff member's **Letters** tab) and click **Delete letter**. The officer who issued it can delete it; an AGM or the
administrator can delete any letter. The program asks twice: first it says what will happen, then you type the
letter number again and write why it is deleted (the reason is kept in the history). Only then does it take the
letter out of the register and its Word
file out of the staff member's documents (the file is kept in the documents folder's `_removed` folder), and writes
the deletion in the history. A deleted extension letter puts its request back to *Approved*, so that the corrected
letter can be issued. The number of a deleted letter is not given to the next letter (it may have been sent);
type it in **Letter No.** to use it again for the corrected letter.

### Sinhala on every PC

Word 2010 and older can put Sinhala vowel signs in the wrong place, on the screen, on paper and in a PDF, although
the letter itself is correct. The program therefore chooses how to make the PDF on each PC:
- **Word 2013 or later:** Word makes the PDF.
- **An older Word, or no Word:** the program makes the PDF itself. This does not depend on Office.
- An **uploaded format** with something the program cannot lay out (for example automatic numbering) is made by
  LibreOffice if it is installed, otherwise by Word; the program warns when only an old Word is left.

On a PC with an old Word or none, an issued letter opens as a PDF: **print it from the PDF**. When you open a Sinhala
letter in an old Word, the program warns you first and offers the PDF.

**Data & Settings → This PC** shows the PC's Word version and Sinhala font, and what makes the PDFs. There:
- **Make PDFs with** changes the choice for this PC only (*Automatic* is recommended);
- **Check page as PDF** and **Check page in Word** open a page with Sinhala phrases beside a picture of how they
  must look. If the two sides differ, letters do not come out correctly that way on this PC;
- **Copy these details** copies the PC's details, to send to whoever looks after the program.

Typing is kept to a minimum in the letter window:
- dates have a **calendar button** at the right of the box;
- answers typed in earlier letters are in each box's drop-down list, most used first;
- values the program works out are grouped under **Worked out by the program – check them**.

The office's letters print the date with the day left blank (for example `2026.09.`) for the signing officer to
write in. Untick **Leave the day of the date blank** to print the full date.

The letters print the office's own wording, as in its letters, with the spelling mistakes of those letters
corrected (for example පරිගණක, යාවත්කාලීන, කළමනාකාරිත්වයේ, ජීවන, ස්ථිර, වාර්තා, සලකා, රාජකාරි, 1958 අංක 15 දරන,
නොවුවහොත්, කොන්දේසිවල, සේවා නියුක්තිකයන්ගේ භාර අරමුදල, සේවක අර්ථසාධක අරමුදල, යුතු වේ, ව්‍යාපෘති අධ්‍යක්ෂ,
අවශ්‍යතාව, කෘතඥතාවද, පෙර දැනුම්දීමක්, සහතික කළ පිටපත්, ජල සම්පාදන, *Permanency*, *Nil*,
*loss of goods*, *Total of item 6 overleaf*). Nothing is translated. To change the words, use **Change the
wording…** (below); to change the layout, upload your own format. A format uploaded for one of these types is used
instead; the built-in one stays in the **Format** list.

The Sinhala in a letter comes only from what the office typed: the staff and project records, the letter window,
and earlier letters. Sinhala saved in letters issued by versions before 1.3.0 (which translated by machine) is not
offered again.

Databases made by an older version are brought up to date when the new version opens them: the new Sinhala
fields and the request fields are added, and letters issued as *Service letter* are listed as *Service
certificate*.

### Changing the wording of the built-in formats

The words of the six built-in formats can be changed in the program, without Word: **Letters → Letter formats →
Change the wording…** (level 4 or above).

1. Choose the **Letter**. The list on the left shows its parts in the order they print: the letter number, who it
   is addressed to, the subject, the letter text, where to report, the closing, who signs, the copies, the
   acceptance slip, and the form's headings. The **letter head** (division and board names, address, telephone,
   fax and e-mail) is at the bottom; it is the same in every letter printed on it, so a change there shows in all
   of them.
2. Click a part and change its words in the box. Under the box:
   - **Insert a field…** puts a field such as `{{name_si}}` where the cursor is; the fields of this letter are at
     the top of the list;
   - **Put back the original** brings back the program's own wording for the part, which is shown below the box
     while yours is different.
3. How to type each kind of part is shown above the box:
   - **Letter text:** leave an empty line between paragraphs. The first paragraph has no number and the others
     are numbered in the letter's own style (2., 3. … or 02., 03. …), so paragraphs can be added, removed or moved
     without renumbering them.
   - **Copies:** one copy on each line, *to whom - why* (a dash with a space before it), for example
     `නියෝජ්‍ය සාමාන්‍යාධිකාරී (මුදල්) - දැන ගැනීම සඳහා`. The copies are numbered in the letter.
   - **Particulars** (service certificate): one item on each line, *heading : details*.
   - Other parts print as typed; a new line in the box is a new line in the letter.
   - To print words in bold write `**like this**`; to underline them write `__like this__`. A longer row of
     underscores, such as `______`, prints as it is.
   - An emptied part is left out of the letter (for example an emptied list of copies leaves out the heading
     *පිටපත්* as well).
4. Changed parts are marked with **●**. The program warns, in orange, when a field of the original wording is no
   longer in the text, when a field is not one it fills (check the spelling: such a field becomes a box to fill in
   when the letter is issued), or when braces do not make a field.
5. **Preview…** shows the format with your wording as a PDF. **Copy all text** copies the wording of the letter, for checking with another tool. **Put back all…**
   brings back the program's own wording in all the changed parts of the letter (not the letter head).
6. Click **Save**. Letters issued from then on, on every PC sharing the database, use the new wording; letters
   already issued do not change. The change is written in the audit log, and the wording is in the database, so
   it is kept in the backups.

Only the parts you change keep your wording: the other parts follow the program's wording, including corrections in
later versions. **Get built-in format…** saves a format with your wording. When an uploaded format is in use for the
letter type, the window says so: your wording is then used only when *NWSDB format (built in)* is chosen in the
letter window, or after the uploaded format is switched off.

### Using your own formats

The built-in formats are the office's own. When the office changes the layout of a format, upload the new one:

1. Open your usual letter in Word.
2. Type a field name in double curly brackets wherever the program should fill something in, for example
   `{{name}}` or `{{contract_end}}`. The field names are listed below. You can use the same field as many times
   as you need. Formatting is kept: if `{{name}}` is bold, the name prints bold.
   - Fields work in the body, in tables, in text boxes, in content controls, and in headers and footers.
   - Capitals and spaces do not matter, and the usual other names are understood: `{{Employee Name}}`,
     `{{NIC No}}`, `{{Ref No}}`, `{{Post}}`, `{{Emp. No}}`, `{{Date}}` and so on fill the same as `{{name}}`,
     `{{nic}}`, `{{letter_no}}`, `{{designation}}`, `{{emp_no}}` and `{{letter_date}}`.
   - A value with more than one line, such as the postal address, prints line by line.
   - A date field can be given a style after a colon: `{{to_date:ymd}}` prints 2027.03.31, `{{to_date:dmy}}`
     31.03.2027, `{{to_date:long}}` 31 March 2027 and `{{to_date:month_si}}` 2027 මාර්තු. Without a style it
     prints 31 Mar 2027.
3. Save the letter as a Word document (**.docx**, not .doc).
4. In the program go to **Letters → Letter formats → Upload format…**. Choose the letter type and the file. The
   program lists the fields it found. A field name it does not know becomes a box to fill in when the letter is
   prepared.

Uploading formats needs level 4 or above. **Get built-in format…** saves a built-in format as a .docx file, with
your office's wording. You can use it as a starting point.

| Field | Fills in |
|---|---|
| `{{letter_no}}` `{{letter_date}}` `{{today}}` | Letter number, letter date, today's date |
| `{{title}}` `{{name}}` `{{full_name}}` | Mr / Mrs / Ms / Eng., name with initials, full name |
| `{{emp_no}}` `{{designation}}` `{{nic}}` `{{dob}}` `{{age}}` `{{gender}}` | From the staff record |
| `{{he_she}}` `{{his_her}}` `{{him_her}}` `{{salutation}}` | he / she, his / her, him / her, Sir / Madam |
| `{{project}}` `{{project_short}}` `{{cost_centre}}` `{{work_place}}` `{{pmu_om}}` | Project details |
| `{{personal_file_no}}` `{{appointment_basis}}` `{{appointment_date}}` `{{duty_report_date}}` | Appointment details |
| `{{contract_end}}` `{{service_period}}` | Present contract end, length of service (for example "4 years 3 months") |
| `{{from_date}}` `{{to_date}}` `{{salary}}` `{{current_salary}}` `{{salary_scale}}` | New period and salary |
| `{{project_closing}}` `{{cabinet_ref}}` `{{cabinet_date}}` `{{circulars}}` | Project closing date, Cabinet decision, circulars |
| `{{office_name}}` `{{office_sub}}` `{{office_address}}` | Letter head (**Data & Settings → Letters**) |
| `{{signatory_name}}` `{{signatory_designation}}` `{{signatory_for}}` | Signing officer |
| `{{copies_to}}` `{{prepared_by}}` | Copies, signed-in user |
| `{{mobile}}` `{{email}}` `{{project_director}}` | Mobile No., e-mail, the project's Project Director |
| `{{extension_ref}}` `{{cabinet_until}}` | Extension request No., project period approved by the Cabinet until |
| `{{name_si}}` `{{title_si}}` `{{designation_si}}` `{{address}}` | Name in Sinhala, මයා / මිය / මෙනවිය, designation in Sinhala, postal address |
| `{{project_si}}` `{{project_short_si}}` | Project name and short name in Sinhala |
| `{{signatory_name_si}}` `{{signatory_designation_si}}` `{{gm_name_si}}` `{{gm_designation_si}}` | Signing officer and General Manager in Sinhala |
| `{{appointment_letter_no}}` `{{appointment_letter_date}}` `{{current_end}}` | Appointment letter, present contract end (before the extension) |
| `{{service_from}}` `{{service_end}}` `{{last_day}}` `{{projects_served}}` `{{end_letter_date}}` | Period of service, last working day, projects served, date of the end of service letter |
| `{{salutation_si}}` | මහත්මයාණෙනි / මහත්මියනි / මෙනවියනි, from the title |

Fields used by particular letter types:

| Letter type | Fields |
|---|---|
| Appointment | `{{interview_date}}` (use `{{interview_date:month_si}}`) `{{period_si}}` `{{project_address_si}}` |
| Contract extension | `{{region_si}}` (regional DGM) `{{office_si}}` (office attached to) |
| Service certificate | `{{leaving_reason}}` |
| End of service | `{{reason_si}}` `{{office_si}}` |
| Release | `{{office_si}}` `{{finance_ref}}` `{{finance_date}}` (finance division's letter: no recoveries) |
| Gratuity particulars | `{{leaving_kind}}` `{{cola}}` `{{professional_allowance}}` `{{compensatory_allowance}}` `{{total_salary}}` `{{service_breaks}}` `{{completed_years}}` `{{gratuity_rate}}` `{{gratuity_gross}}` `{{deduction}}` `{{gratuity_net}}` `{{bank_details}}` |

If a field has no value, the letter shows `……………………` so it can be completed by hand. The exceptions are the
office sub-heading, address, "for", copies and prepared-by fields, which are left out entirely.

## 8. Circular texts

**Approvals & Circulars → Circular texts** holds the full text of two circulars. The text is built into the
program, so it works without the database or a network:

- **Management Services Circular No. 02/2026** – Implementation Modality and Human Resource Utilization for
  Development Projects. This includes Annexure 01 (basic qualifications by category and project cost) and
  Annexure 02 (salary scales).
- **Public Administration Circular No. 10/2025** – Revision of Salaries of the Public Service. This includes
  Schedule I (salary codes of each service and post) and Schedule II (the 2025 salary structure and scales).

How to use it:

- **Search.** Type in the search box to list every section with all of your words. Part of a word is enough, so
  "retire" also finds "retirement". If the whole text you typed appears as written (for example a salary code
  such as `MN 7-2025`), only those sections are listed. You can also type a section number such as `2.2.9`.
  Numbers match with or without commas (`61880` or `61,880`). Words of a heading count for every section under
  it, so "engineer qualifications" finds the engineer categories of Annexure 01. Matches are highlighted. In a
  long table only the matching rows are shown.
- **Topic.** Pick a topic, such as *Overtime and holiday pay* or *Contracts, renewal and extension*, to see every
  provision on it from both circulars on one page. Topics can be combined with a search.
- **Circular.** Choose one circular to search it alone and see its full contents.
- **Contents.** Click any section on the left to read it in place in the whole circular. While searching, the
  contents show only the sections found and the headings above them.
- **Open original PDF** opens the scanned circular. The page number of each section is shown next to it, so the
  original can be checked.

Everything in the reader is the circular's own wording, with three exceptions, all of them marked:

- headings in *grey italics* are captions added to make the contents easier to scan
- boxed **notes** explain the layout
- a few obvious spelling slips in Schedule I are corrected

The Sinhala and Tamil columns of Schedules I and II are only in the PDF.

To add another circular later, IT can type it into `assets/circulars` in the same format and list it in
`wspstaff/circulars.py`. The format is described at the top of that file.

## 9. Notifications

The bell at the top right shows unread notifications. New ones also appear as a Windows notification; untick
**Windows pop-ups** in the bell panel to turn that off. Each user sees only what concerns their level and
projects. Clicking a notification opens the record.

| Event | Shown to |
|---|---|
| A request is waiting for your recommendation or approval | Level 3 / level 4 |
| Your request was approved, not recommended, returned or rejected, or its letter was issued | The officers who prepared and submitted it |
| A request has waited at one stage for more than 7 days | Level 3 / level 4 |
| A contract has expired, or ends within 7 or 30 days | Level 2 and above |
| Someone reaches the age limit within 90 days | Level 2 and above |
| A project closes within 90 days (a Cabinet decision is needed to extend) | Level 2 and above |
| A new appointment, Cabinet decision or circular is recorded | Level 2 and above |

## 10. Backups and safety

The program backs up the data by itself; nobody has to remember to do it.

- **When.** A backup is made a few seconds after the program starts, every 4 hours while it is open, and when it
  closes. When several PCs share the database, a PC does not make one when another PC has just made one.
- **Checked.** Each backup is opened and checked (SQLite reads every page of it, then the staff and users are read
  from it) before it is kept. A backup that fails the check is not kept, and the earlier good backups are not
  touched. If the check finds the database itself damaged, the program says so – then use **Restore from a
  backup…** with the newest good backup.
- **Kept** in `WSP Staff Backups` next to the database: one backup for each of the last 14 days on which the
  program was used, and the first backup of each month for the last 12 months. Backups made before an update or a
  restore are never removed by the program.
- **Before an update.** The first time a new version of the program opens the database, a copy of it is kept as it
  was (`WSP Staff before version 1.3.1 ….db`).
- **Data & Settings → Data & backups → Backups** shows when the newest backup was made. It shows in red when the
  newest backup is more than 2 days old or the last backup failed, and a message appears at the foot of the window.
  - **Back up now** makes and checks a backup at once.
  - **Save a copy elsewhere…** saves a backup where you choose.
  - **Restore from a backup…** (System Administrator) checks the backup first and saves a copy of the present data
    before replacing it, so a restore can itself be undone.
  - **Open backups folder**.
- **Second copy on another drive (recommended).** Backups next to the database are lost with it if that disk,
  the PC or the shared folder fails. Under **Second copy on another drive** the System Administrator chooses a
  folder on another drive: a USB drive, a second disk or a server folder. This is set on each PC. Every backup,
  all scanned documents and saved letters, and the letter formats are then copied to
  `WSP Staff - second copy` in that folder: when the program starts, every 4 hours and when it closes (the
  documents are copied while the program is open). Only new or changed files are copied. Files removed in the
  program are kept in the copy. **Copy now** copies at once. If the drive is not connected, the program says so
  and copies the next time. The `READ ME.txt` in that folder explains how to use the copy after a failure.
- Ask IT to include the shared folder in the server's normal backups as well.
- The program log is in `%LOCALAPPDATA%\WSP Project Staff\WSP Staff.log`. Send it to IT if something goes wrong.

## 11. Program updates

1. Put a new `WSP Project Staff Setup x.y.z.exe` in a shared *update folder*.
2. Set the folder under **Data & Settings → Data & backups → Program updates**.

Each PC then offers the update at start-up. The update keeps the database, documents and settings. Uninstalling
also leaves them in place.

## 12. Building the program (IT)

### On GitHub
Every push builds the installer automatically on a clean Windows machine (`.github/workflows/build-windows.yml`).
The build then:
- runs the tests
- self-tests the program
- installs it silently, self-tests the installed copy and uninstalls it
- types Sinhala into the program's boxes the way the Windows Sinhala keyboards and Sinhala typing programs do, and
  compares the result with a plain Windows text box (`tools/typing_check.py`, artifact **typing-check**)
- makes every letter, with fictitious staff, into a PDF without Word, to look at (`tools/pdf_check.py`, artifact
  **letters-pdf**)

The installer and its SHA-256 checksum are under **Actions → the run → Artifacts → WSP-Project-Staff-Setup**.
Artifacts are kept for 3 days, to save storage.

For a download link that does not expire, publish a release on GitHub (**Releases → Draft a new release**). Its tag
must be `v` followed by the program version, for example `v1.0.0` for `VERSION = "1.0.0"`. Publishing the release
builds and tests the tagged code in the same way, then attaches `WSP-Project-Staff-Setup-x.y.z.exe` and its
checksum to the release after about 15–20 minutes. To attach the installer to a release that already exists, open
**Actions → Build Windows installer → Run workflow** and enter the release tag.

### On a Windows PC
Requirements: Python 3.12 or 3.13, and Inno Setup 6.3 or later. Run:
```powershell
cd WSPStaff
powershell -ExecutionPolicy Bypass -File build.ps1
```
The result is `Output\WSP Project Staff Setup x.y.z.exe` and its `.sha256` checksum file.

### Changing the version
The version number is kept in one place: `VERSION` in `wspstaff/theme.py`. The exe properties, the installer
and the About box all take it from there.

### Code signing
Signing removes the SmartScreen warning. Before running `build.ps1`, set these two environment variables:
- `WSPSTAFF_SIGN_PFX`: path to the .pfx certificate
- `WSPSTAFF_SIGN_PASS`: its password

Never put the certificate or its password in the repository.

### Developing
```
pip install -r requirements-dev.txt
python main.py
pytest
```
