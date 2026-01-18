from pypdf import PdfWriter

# List your input PDF files in order
pdf_files = [
  "muscogee/muscogee_1.pdf",
  "muscogee/muscogee_2.pdf",
  "muscogee/muscogee_3.pdf",
]

merger = PdfMerger()

for pdf in pdf_files:
    merger.append(pdf)

# Output merged file
merger.write("combined.pdf")
merger.close()

