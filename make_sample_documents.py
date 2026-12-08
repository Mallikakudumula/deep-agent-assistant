"""Optional: regenerates the sample PDF and Word documents in ./documents.
Needs:  pip install reportlab python-docx   (the generated files are already included)"""
from pathlib import Path

DOCS = Path(__file__).parent / "documents"


def make_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    st = getSampleStyleSheet()
    sections = [
        ("Employee Handbook", None),
        ("Probation Period",
         "New employees serve a probation period of 90 days. During probation either side may end the employment "
         "with 7 days written notice. Performance is reviewed at 45 days and again at 90 days."),
        ("Notice Period",
         "After confirmation the notice period is 60 days for all employees. Employees who manage critical systems "
         "must complete a written handover plan before their last working day."),
        ("PAGEBREAK", None),
        ("Travel Expense Reimbursement",
         "Submit travel claims in the finance portal within 15 days of the trip. Attach original bills for any "
         "expense above Rs. 500. The hotel limit is Rs. 6,000 per night and the daily food allowance is Rs. 1,200. "
         "Approved claims are paid with the next monthly salary."),
        ("Code of Conduct",
         "Treat every colleague with respect. Harassment and discrimination are not tolerated. Concerns can be "
         "reported to HR in confidence at hr@example-company.com."),
        ("Dress Code", "Business casual is expected in the office. Casual wear is allowed on Fridays."),
    ]
    story = []
    for title, body in sections:
        if title == "PAGEBREAK":
            story.append(PageBreak())
        elif body is None:
            story += [Paragraph(title, st["Title"]), Spacer(1, 10)]
        else:
            story += [Paragraph(title, st["Heading2"]), Paragraph(body, st["BodyText"]), Spacer(1, 10)]
    SimpleDocTemplate(str(DOCS / "employee_handbook.pdf"), pagesize=A4).build(story)


def make_docx():
    from docx import Document

    d = Document()
    d.add_heading("IT Security Policy", 0)
    d.add_heading("Password Rules", 1)
    d.add_paragraph("Passwords must be at least 12 characters long and include upper case, lower case, a number and a "
                    "symbol. Passwords must be changed every 90 days and must never be shared. Use the approved "
                    "password manager to store them.")
    d.add_heading("VPN Usage", 1)
    d.add_paragraph("The company VPN is mandatory when working remotely. The VPN disconnects automatically after "
                    "30 minutes of inactivity.")
    d.add_heading("Reporting a Security Incident", 1)
    d.add_paragraph("Report any suspected security incident to it-help@example-company.com within 1 hour. Do not delete "
                    "suspicious emails, disconnect the device from the network and take a screenshot of the issue.")
    d.add_heading("Device Rules", 1)
    d.add_paragraph("Disk encryption must be enabled on all laptops. Screens lock automatically after 5 minutes. "
                    "USB storage devices are blocked by default.")
    d.add_heading("Incident Response Times", 1)
    t = d.add_table(rows=1, cols=2)
    t.style = "Table Grid"
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Severity", "Response time"
    for sev, rt in [("Critical", "1 hour"), ("High", "4 hours"), ("Normal", "1 business day")]:
        r = t.add_row().cells
        r[0].text, r[1].text = sev, rt
    d.save(DOCS / "it_security_policy.docx")


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    make_pdf()
    make_docx()
    print("Created employee_handbook.pdf and it_security_policy.docx")
