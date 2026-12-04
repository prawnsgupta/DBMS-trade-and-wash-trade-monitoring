<#
  Finishes a report built by build_rvce_report.py in Microsoft Word: inserts the table of contents
  and list of figures, adds page numbers, refreshes all fields, saves, and exports a PDF.
    powershell -ExecutionPolicy Bypass -File .\scripts\finish_word.ps1 <report.docx> <report.pdf>
#>
param([Parameter(Mandatory)][string]$Docx, [Parameter(Mandatory)][string]$Pdf)
$ErrorActionPreference = 'Stop'
$Docx = (Resolve-Path $Docx).Path
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {
  $doc = $word.Documents.Open($Docx)
  foreach ($p in @($doc.Paragraphs)) {
    $t = $p.Range.Text.Trim()
    if ($t -eq '[[TOC]]' -or $t -eq '[[LOF]]') {
      $r = $p.Range
      $r.MoveEnd(1, -1) | Out-Null           # keep the paragraph mark
      $r.Text = ''
      if ($t -eq '[[TOC]]') { $doc.TablesOfContents.Add($r, $true, 1, 2) | Out-Null }
      else { $doc.Fields.Add($r, -1, 'TOC \h \z \t "Figure Caption,1"', $false) | Out-Null }
    }
  }
  $footer = $doc.Sections(1).Footers(1)
  if ($footer.PageNumbers.Count -eq 0) { $footer.PageNumbers.Add(1, $false) | Out-Null }
  $doc.Fields.Update() | Out-Null
  foreach ($toc in @($doc.TablesOfContents)) { $toc.Update() }
  $doc.Fields.Update() | Out-Null
  $doc.Save()
  $doc.ExportAsFixedFormat($Pdf, 17)
  "Pages: " + $doc.ComputeStatistics(2)
  $doc.Close($false)
} finally { $word.Quit() }
