"""
Export Service - Generate PDF, DOCX, JSON reports
"""
import io
import json
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, BinaryIO
from pathlib import Path

from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor, black, white, red, orange, yellow, green
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from docx import Document as DocxDocument
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

from config import get_settings
from utils.aws_clients import s3
from models.schemas import (
    AnalysisResult, ExportFormat, RiskLevel, RedFlagCategory
)

logger = logging.getLogger(__name__)
settings = get_settings()


class ExportService:
    def __init__(self):
        self.s3_client = s3()
        self.bucket = settings.S3_BUCKET_NAME
        self.exports_prefix = settings.S3_EXPORTS_PREFIX
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom paragraph styles"""
        self.styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=self.styles['Title'],
            fontSize=24,
            textColor=HexColor('#1a3c5e'),
            spaceAfter=6,
            alignment=TA_CENTER
        ))
        
        self.styles.add(ParagraphStyle(
            name='SectionHeader',
            parent=self.styles['Heading2'],
            fontSize=14,
            textColor=HexColor('#1a3c5e'),
            spaceBefore=16,
            spaceAfter=8,
            borderWidth=0,
            borderPadding=0
        ))
        
        self.styles.add(ParagraphStyle(
            name='RiskCritical',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=red,
            fontName='Helvetica-Bold'
        ))
        
        self.styles.add(ParagraphStyle(
            name='RiskHigh',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=orange,
            fontName='Helvetica-Bold'
        ))
        
        self.styles.add(ParagraphStyle(
            name='RiskModerate',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=HexColor('#cc8800'),
            fontName='Helvetica-Bold'
        ))
        
        self.styles.add(ParagraphStyle(
            name='RiskLow',
            parent=self.styles['Normal'],
            fontSize=11,
            textColor=green,
            fontName='Helvetica-Bold'
        ))
    
    async def generate_export(
        self,
        analysis: AnalysisResult,
        document: Dict[str, Any],
        format: ExportFormat,
        include_analysis: bool = True,
        include_original: bool = False,
        language: str = "en"
    ) -> Dict[str, Any]:
        """Generate export file and upload to S3"""
        
        export_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        
        if format == ExportFormat.PDF:
            filename = f"rental_analysis_{document['filename']}_{timestamp}.pdf"
            content = self._generate_pdf(analysis, document, include_analysis, include_original)
            content_type = "application/pdf"
        elif format == ExportFormat.DOCX:
            filename = f"rental_analysis_{document['filename']}_{timestamp}.docx"
            content = self._generate_docx(analysis, document, include_analysis, include_original)
            content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        else:  # JSON
            filename = f"rental_analysis_{document['filename']}_{timestamp}.json"
            content = self._generate_json(analysis, document, include_analysis, include_original)
            content_type = "application/json"
        
        # Upload to S3
        s3_key = f"{self.exports_prefix}{export_id}/{filename}"
        
        try:
            self.s3_client.put_object(
                Bucket=self.bucket,
                Key=s3_key,
                Body=content if isinstance(content, bytes) else content.encode('utf-8'),
                ContentType=content_type,
                Metadata={
                    'export_id': export_id,
                    'document_id': analysis.document_id,
                    'format': format.value
                }
            )
        except Exception as e:
            logger.error(f"S3 upload failed: {e}")
            raise
        
        # Generate presigned URL
        download_url = self.s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': self.bucket, 'Key': s3_key},
            ExpiresIn=settings.S3_PRESIGNED_URL_EXPIRY
        )
        
        return {
            'export_id': export_id,
            'filename': filename,
            'download_url': download_url,
            'format': format,
            'file_size': len(content) if isinstance(content, bytes) else len(content.encode('utf-8')),
            'expires_at': datetime.utcnow()
        }
    
    def _generate_pdf(
        self,
        analysis: AnalysisResult,
        document: Dict[str, Any],
        include_analysis: bool,
        include_original: bool
    ) -> bytes:
        """Generate PDF report"""
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=20*mm,
            leftMargin=20*mm,
            topMargin=20*mm,
            bottomMargin=20*mm
        )
        
        story = []
        
        # ===== COVER PAGE =====
        story.append(Spacer(1, 50*mm))
        story.append(Paragraph("Rental Agreement Risk Analysis Report", self.styles['CustomTitle']))
        story.append(Spacer(1, 10*mm))
        
        # Document info table
        doc_info = [
            ['Document:', document.get('filename', 'Unknown')],
            ['Document Type:', document.get('type', 'Rental Agreement').replace('_', ' ').title()],
            ['Analysis Date:', analysis.created_at.strftime('%B %d, %Y at %H:%M UTC')],
            ['Document Language:', document.get('language', 'en').upper()],
            ['Pages Analyzed:', str(document.get('page_count', 1))],
        ]
        
        info_table = Table(doc_info, colWidths=[50*mm, 100*mm])
        info_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 11),
            ('TEXTCOLOR', (0, 0), (0, -1), HexColor('#555555')),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(info_table)
        
        story.append(Spacer(1, 15*mm))
        
        # Risk Score - Prominent display
        risk = analysis.risk_score
        risk_color = self._get_risk_color(risk.level)
        risk_style = ParagraphStyle(
            'RiskDisplay',
            parent=self.styles['Normal'],
            fontSize=36,
            textColor=risk_color,
            fontName='Helvetica-Bold',
            alignment=TA_CENTER
        )
        story.append(Paragraph(f"Risk Score: {risk.score}/100", risk_style))
        story.append(Paragraph(f"Risk Level: {risk.level.value.upper()}", ParagraphStyle(
            'RiskLevel', parent=self.styles['Normal'], fontSize=16, textColor=risk_color, alignment=TA_CENTER
        )))
        story.append(Spacer(1, 5*mm))
        story.append(Paragraph(risk.explanation, ParagraphStyle(
            'RiskExplanation', parent=self.styles['Normal'], fontSize=11, alignment=TA_CENTER, textColor=HexColor('#555555')
        )))
        
        story.append(PageBreak())
        
        # ===== EXECUTIVE SUMMARY =====
        story.append(Paragraph("Executive Summary", self.styles['SectionHeader']))
        story.append(HRFlowable(width="100%", thickness=1, color=HexColor('#1a3c5e')))
        story.append(Spacer(1, 3*mm))
        
        summary_text = (
            f"This report analyzes the rental agreement \"{document.get('filename', 'Unknown')}\" "
            f"for potential legal risks and unfavorable terms. The agreement received an overall "
            f"risk score of <b>{risk.score}/100</b> ({risk.level.value.upper()}). "
            f"{len(analysis.red_flags)} red flags were identified across "
            f"{len(set(f.category for f in analysis.red_flags))} categories. "
            f"{len(analysis.missing_clauses)} important clauses are missing from the agreement."
        )
        story.append(Paragraph(summary_text, self.styles['Normal']))
        story.append(Spacer(1, 5*mm))
        
        if include_analysis:
            # ===== RED FLAGS =====
            if analysis.red_flags:
                story.append(Paragraph("Red Flags Identified", self.styles['SectionHeader']))
                story.append(HRFlowable(width="100%", thickness=1, color=HexColor('#1a3c5e')))
                story.append(Spacer(1, 3*mm))
                
                for i, flag in enumerate(analysis.red_flags, 1):
                    story.append(self._create_flag_section(i, flag))
            
            # ===== MISSING CLAUSES =====
            if analysis.missing_clauses:
                story.append(PageBreak())
                story.append(Paragraph("Missing Clauses", self.styles['SectionHeader']))
                story.append(HRFlowable(width="100%", thickness=1, color=HexColor('#1a3c5e')))
                story.append(Spacer(1, 3*mm))
                
                for i, clause in enumerate(analysis.missing_clauses, 1):
                    story.append(self._create_missing_clause_section(i, clause))
            
            # ===== BENCHMARK COMPARISON =====
            if analysis.benchmark_comparison:
                story.append(PageBreak())
                story.append(Paragraph("Area Benchmark Comparison", self.styles['SectionHeader']))
                story.append(HRFlowable(width="100%", thickness=1, color=HexColor('#1a3c5e')))
                story.append(Spacer(1, 3*mm))
                story.append(self._create_benchmark_section(analysis.benchmark_comparison))
            
            # ===== LEGAL COMPLIANCE =====
            if analysis.legal_compliance:
                story.append(PageBreak())
                story.append(Paragraph("Legal Compliance Check", self.styles['SectionHeader']))
                story.append(HRFlowable(width="100%", thickness=1, color=HexColor('#1a3c5e')))
                story.append(Spacer(1, 3*mm))
                story.append(self._create_compliance_section(analysis.legal_compliance))
            
            # ===== NEGOTIATION SUGGESTIONS =====
            if analysis.negotiation_suggestions:
                story.append(PageBreak())
                story.append(Paragraph("Negotiation Suggestions", self.styles['SectionHeader']))
                story.append(HRFlowable(width="100%", thickness=1, color=HexColor('#1a3c5e')))
                story.append(Spacer(1, 3*mm))
                
                for i, suggestion in enumerate(analysis.negotiation_suggestions, 1):
                    story.append(self._create_negotiation_section(i, suggestion))
        
        # ===== FOOTER =====
        story.append(Spacer(1, 20*mm))
        story.append(HRFlowable(width="100%", thickness=0.5, color=HexColor('#cccccc')))
        story.append(Spacer(1, 3*mm))
        story.append(Paragraph(
            "This report is generated for informational purposes only and does not constitute legal advice. "
            "Please consult a qualified attorney for legal matters.",
            ParagraphStyle('Disclaimer', parent=self.styles['Normal'], fontSize=8, textColor=HexColor('#888888'), alignment=TA_CENTER)
        ))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    def _create_flag_section(self, index: int, flag: Any) -> list:
        """Create PDF section for a red flag"""
        elements = []
        
        severity = flag.severity
        risk_style = f'Risk{severity.value.capitalize()}'
        
        # Flag header
        header = f"{index}. {flag.category.value.replace('_', ' ').title()}"
        elements.append(Paragraph(header, self.styles['Heading3']))
        
        # Severity badge
        severity_text = f"Severity: {severity.value.upper()}"
        elements.append(Paragraph(severity_text, self.styles[risk_style]))
        
        # Original text
        elements.append(Paragraph("<b>Problematic Clause:</b>", self.styles['Normal']))
        elements.append(Paragraph(
            f"<i>{flag.original_text[:300]}{'...' if len(flag.original_text) > 300 else ''}</i>",
            ParagraphStyle('ClauseText', parent=self.styles['Normal'], fontSize=10, 
                          leftIndent=10, textColor=HexColor('#333333'), borderColor=HexColor('#dddddd'),
                          borderWidth=0.5, borderPadding=5, backColor=HexColor('#fafafa'))
        ))
        
        # Explanation
        elements.append(Paragraph("<b>Why This Is Risky:</b>", self.styles['Normal']))
        elements.append(Paragraph(flag.explanation, self.styles['Normal']))
        
        if flag.beginner_explanation:
            elements.append(Paragraph("<b>Simple Explanation:</b>", self.styles['Normal']))
            elements.append(Paragraph(flag.beginner_explanation, ParagraphStyle(
                'Beginner', parent=self.styles['Normal'], fontSize=10, textColor=HexColor('#444444'), leftIndent=10
            )))
        
        # Suggestion
        elements.append(Paragraph("<b>Suggested Negotiation:</b>", self.styles['Normal']))
        elements.append(Paragraph(flag.suggestion, ParagraphStyle(
            'Suggestion', parent=self.styles['Normal'], fontSize=10, leftIndent=10, textColor=HexColor('#1a3c5e')
        )))
        
        # Counter clause
        if flag.counter_clause:
            elements.append(Paragraph("<b>Proposed Replacement Clause:</b>", self.styles['Normal']))
            elements.append(Paragraph(
                flag.counter_clause,
                ParagraphStyle('CounterClause', parent=self.styles['Normal'], fontSize=10, 
                              leftIndent=10, rightIndent=10, backColor=HexColor('#e8f0fe'),
                              borderColor=HexColor('#1a3c5e'), borderWidth=0.5, borderPadding=8)
            ))
        
        # Legal reference
        if flag.legal_reference:
            elements.append(Paragraph(f"<b>Legal Reference:</b> {flag.legal_reference}", 
                                    ParagraphStyle('LegalRef', parent=self.styles['Normal'], fontSize=9, textColor=HexColor('#666666'))))
        
        elements.append(Spacer(1, 4*mm))
        return elements
    
    def _create_missing_clause_section(self, index: int, clause: Any) -> list:
        """Create PDF section for missing clause"""
        elements = []
        
        elements.append(Paragraph(f"{index}. {clause.clause_name.replace('_', ' ').title()}", self.styles['Heading3']))
        elements.append(Paragraph(f"<b>Importance:</b> {clause.importance.value.upper()}", 
                                self.styles[f'Risk{clause.importance.value.capitalize()}']))
        elements.append(Paragraph(f"<b>Description:</b> {clause.description}", self.styles['Normal']))
        elements.append(Paragraph(f"<b>Suggested Clause Text:</b>", self.styles['Normal']))
        elements.append(Paragraph(
            clause.suggested_text,
            ParagraphStyle('SuggestedClause', parent=self.styles['Normal'], fontSize=10, 
                          leftIndent=10, rightIndent=10, backColor=HexColor('#e8f0fe'),
                          borderColor=HexColor('#1a3c5e'), borderWidth=0.5, borderPadding=8)
        ))
        if clause.legal_reference:
            elements.append(Paragraph(f"<b>Legal Basis:</b> {clause.legal_reference}", 
                                    ParagraphStyle('LegalRef', parent=self.styles['Normal'], fontSize=9, textColor=HexColor('#666666'))))
        elements.append(Spacer(1, 4*mm))
        return elements
    
    def _create_benchmark_section(self, benchmark: Any) -> list:
        """Create PDF section for benchmark comparison"""
        elements = []
        
        data = [
            ['Metric', 'Your Agreement', 'Area Benchmark', 'Status'],
            ['Average Rent', 
             f"₹{benchmark.user_rent:,.0f}/month" if benchmark.user_rent else "Not specified",
             f"₹{benchmark.benchmark_avg_rent:,.0f}/month",
             "⚠️ High" if benchmark.rent_difference_percent and benchmark.rent_difference_percent > 20 else "✓ Fair"],
            ['Security Deposit',
             f"{benchmark.user_deposit_months} months" if benchmark.user_deposit_months else "Not specified",
             f"Max {benchmark.benchmark_max_deposit_months} months",
             "✓ Compliant" if benchmark.deposit_compliant else "⚠️ Exceeds limit"],
            ['Notice Period',
             "As per agreement",
             f"{benchmark.benchmark_notice_period_days} days",
             "Check agreement"],
        ]
        
        table = Table(data, colWidths=[35*mm, 40*mm, 40*mm, 40*mm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), HexColor('#1a3c5e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#cccccc')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, HexColor('#f5f5f5')]),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 5*mm))
        
        if benchmark.issues:
            elements.append(Paragraph("<b>Issues Identified:</b>", self.styles['Normal']))
            for issue in benchmark.issues:
                elements.append(Paragraph(f"• {issue}", ParagraphStyle('Issue', parent=self.styles['Normal'], leftIndent=15)))
        
        elements.append(Paragraph(f"<b>Recommendation:</b> {benchmark.recommendation}", self.styles['Normal']))
        return elements
    
    def _create_compliance_section(self, compliance: Any) -> list:
        """Create PDF section for legal compliance"""
        elements = []
        
        elements.append(Paragraph(f"<b>Applicable Laws:</b> {', '.join(compliance.applicable_acts)}", self.styles['Normal']))
        elements.append(Spacer(1, 3*mm))
        
        # Compliance table
        data = [['Requirement', 'Compliant', 'Details']]
        for check, result in compliance.compliance_checks.items():
            data.append([
                check.replace('_', ' ').title(),
                '✓ Yes' if result else '✗ No',
                ''
            ])
        
        table = Table(data, colWidths=[60*mm, 25*mm, 70*mm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), HexColor('#1a3c5e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#cccccc')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, HexColor('#f5f5f5')]),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 5*mm))
        
        if compliance.violations:
            elements.append(Paragraph("<b>Violations Found:</b>", self.styles['Normal']))
            for v in compliance.violations:
                elements.append(Paragraph(
                    f"• {v.get('requirement', '')}: {v.get('violation', '')} "
                    f"({v.get('law_reference', '')}) - {v.get('severity', '').upper()}",
                    ParagraphStyle('Violation', parent=self.styles['Normal'], leftIndent=15, fontSize=9)
                ))
        
        return elements
    
    def _create_negotiation_section(self, index: int, suggestion: Any) -> list:
        """Create PDF section for negotiation suggestion"""
        elements = []
        
        elements.append(Paragraph(f"{index}. {suggestion.category.value.replace('_', ' ').title()}", self.styles['Heading3']))
        elements.append(Paragraph(f"<b>Original Clause:</b> {suggestion.original_clause[:200]}...", self.styles['Normal']))
        elements.append(Spacer(1, 2*mm))
        elements.append(Paragraph("<b>Ready-to-Send Message:</b>", self.styles['Normal']))
        elements.append(Paragraph(
            suggestion.suggested_message,
            ParagraphStyle('Message', parent=self.styles['Normal'], fontSize=9, 
                          leftIndent=10, rightIndent=10, backColor=HexColor('#f0f0f0'),
                          borderColor=HexColor('#cccccc'), borderWidth=0.5, borderPadding=8)
        ))
        elements.append(Spacer(1, 4*mm))
        return elements
    
    def _get_risk_color(self, level: RiskLevel) -> HexColor:
        colors = {
            RiskLevel.LOW: green,
            RiskLevel.MODERATE: HexColor('#cc8800'),
            RiskLevel.HIGH: orange,
            RiskLevel.CRITICAL: red
        }
        return colors.get(level, black)
    
    def _generate_docx(
        self,
        analysis: AnalysisResult,
        document: Dict[str, Any],
        include_analysis: bool,
        include_original: bool
    ) -> bytes:
        """Generate DOCX report"""
        
        doc = DocxDocument()
        
        # Styles
        style = doc.styles['Normal']
        font = style.font
        font.name = 'Calibri'
        font.size = Pt(11)
        
        # Title
        title = doc.add_heading('Rental Agreement Risk Analysis Report', 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # Document info table
        table = doc.add_table(rows=5, cols=2, style='Light Grid Accent 1')
        info = [
            ('Document:', document.get('filename', 'Unknown')),
            ('Document Type:', document.get('type', 'Rental Agreement').replace('_', ' ').title()),
            ('Analysis Date:', analysis.created_at.strftime('%B %d, %Y')),
            ('Language:', document.get('language', 'en').upper()),
            ('Pages:', str(document.get('page_count', 1))),
        ]
        for i, (label, value) in enumerate(info):
            table.rows[i].cells[0].text = label
            table.rows[i].cells[1].text = value
            for cell in table.rows[i].cells:
                for paragraph in cell.paragraphs:
                    paragraph.style.font.size = Pt(11)
        
        doc.add_paragraph()
        
        # Risk Score
        risk = analysis.risk_score
        risk_para = doc.add_paragraph()
        risk_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = risk_para.add_run(f"Risk Score: {risk.score}/100")
        run.bold = True
        run.font.size = Pt(24)
        run.font.color.rgb = self._get_risk_color_rgb(risk.level)
        
        level_para = doc.add_paragraph()
        level_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = level_para.add_run(f"Risk Level: {risk.level.value.upper()}")
        run.bold = True
        run.font.size = Pt(16)
        run.font.color.rgb = self._get_risk_color_rgb(risk.level)
        
        doc.add_paragraph(risk.explanation).alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        doc.add_page_break()
        
        if include_analysis:
            # Red Flags
            if analysis.red_flags:
                doc.add_heading('Red Flags Identified', level=1)
                for i, flag in enumerate(analysis.red_flags, 1):
                    doc.add_heading(f'{i}. {flag.category.value.replace("_", " ").title()}', level=2)
                    
                    # Severity
                    p = doc.add_paragraph()
                    run = p.add_run(f"Severity: {flag.severity.value.upper()}")
                    run.bold = True
                    run.font.color.rgb = self._get_risk_color_rgb(flag.severity)
                    
                    # Original text
                    doc.add_paragraph('Problematic Clause:', style='Intense Quote')
                    doc.add_paragraph(flag.original_text[:300] + ('...' if len(flag.original_text) > 300 else ''))
                    
                    # Explanation
                    doc.add_paragraph('Why This Is Risky:', style='Intense Quote')
                    doc.add_paragraph(flag.explanation)
                    
                    if flag.beginner_explanation:
                        doc.add_paragraph('Simple Explanation:', style='Intense Quote')
                        doc.add_paragraph(flag.beginner_explanation)
                    
                    # Suggestion
                    doc.add_paragraph('Suggested Negotiation:', style='Intense Quote')
                    doc.add_paragraph(flag.suggestion)
                    
                    if flag.counter_clause:
                        doc.add_paragraph('Proposed Replacement Clause:', style='Intense Quote')
                        p = doc.add_paragraph(flag.counter_clause)
                        p.style = doc.styles['Normal']
                    
                    if flag.legal_reference:
                        doc.add_paragraph(f'Legal Reference: {flag.legal_reference}')
                    
                    doc.add_paragraph()
            
            # Missing Clauses
            if analysis.missing_clauses:
                doc.add_heading('Missing Clauses', level=1)
                for i, clause in enumerate(analysis.missing_clauses, 1):
                    doc.add_heading(f'{i}. {clause.clause_name.replace("_", " ").title()}', level=2)
                    
                    p = doc.add_paragraph()
                    run = p.add_run(f"Importance: {clause.importance.value.upper()}")
                    run.bold = True
                    run.font.color.rgb = self._get_risk_color_rgb(clause.importance)
                    
                    doc.add_paragraph(f"Description: {clause.description}")
                    doc.add_paragraph('Suggested Clause Text:', style='Intense Quote')
                    doc.add_paragraph(clause.suggested_text)
                    
                    if clause.legal_reference:
                        doc.add_paragraph(f'Legal Basis: {clause.legal_reference}')
                    
                    doc.add_paragraph()
        
        # Save to bytes
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        return buffer.getvalue()
    
    def _get_risk_color_rgb(self, level: RiskLevel) -> RGBColor:
        colors = {
            RiskLevel.LOW: RGBColor(0, 128, 0),
            RiskLevel.MODERATE: RGBColor(204, 136, 0),
            RiskLevel.HIGH: RGBColor(255, 165, 0),
            RiskLevel.CRITICAL: RGBColor(255, 0, 0)
        }
        return colors.get(level, RGBColor(0, 0, 0))
    
    def _generate_json(
        self,
        analysis: AnalysisResult,
        document: Dict[str, Any],
        include_analysis: bool,
        include_original: bool
    ) -> str:
        """Generate JSON export"""
        
        export_data = {
            "metadata": {
                "export_version": "1.0",
                "generated_at": datetime.utcnow().isoformat(),
                "document": {
                    "filename": document.get('filename'),
                    "type": document.get('type'),
                    "language": document.get('language'),
                    "page_count": document.get('page_count')
                }
            },
            "analysis": analysis.model_dump(mode='json') if include_analysis else {}
        }
        
        return json.dumps(export_data, indent=2, default=str)


export_service = ExportService()