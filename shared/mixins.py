import io
from django.contrib import messages
from django.shortcuts import redirect
from django.http import HttpResponse


class ExportMixin:
    """
    Mixin genérico para exportar el queryset filtrado de cualquier ListView
    a PDF o Excel. Detecta el parámetro GET ?export=pdf|excel.

    La vista que lo use debe definir:
      export_headers : list[str]   — cabeceras de columna
      get_export_row(obj) -> list  — valores por fila

    Opcionales:
      export_filename : str  — nombre base del archivo (sin extensión)
      export_title    : str  — título que aparece en el PDF
    """

    export_filename = 'export'
    export_headers: list = []

    def get_export_row(self, obj):
        raise NotImplementedError('Define get_export_row() en la vista.')

    # ------------------------------------------------------------------ #
    # dispatch: intercepta antes de que ListView procese la petición       #
    # ------------------------------------------------------------------ #
    def dispatch(self, request, *args, **kwargs):
        fmt = request.GET.get('export', '')
        if fmt == 'pdf':
            return self._export_pdf()
        if fmt == 'excel':
            return self._export_excel()
        return super().dispatch(request, *args, **kwargs)

    def _rows(self):
        return list(self.get_queryset())

    # ------------------------------------------------------------------ #
    # Excel                                                                #
    # ------------------------------------------------------------------ #
    def _export_excel(self):
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = self.export_filename[:31]

        ws.append(self.export_headers)
        for cell in ws[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='343A40')
            cell.alignment = Alignment(horizontal='center')

        for obj in self._rows():
            ws.append(self.get_export_row(obj))

        for col in ws.columns:
            max_len = max((len(str(c.value or '')) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 55)

        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="{self.export_filename}.xlsx"'
        wb.save(response)
        return response

    # ------------------------------------------------------------------ #
    # PDF                                                                  #
    # ------------------------------------------------------------------ #
    def _export_pdf(self):
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import (
            SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer,
        )

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            leftMargin=20, rightMargin=20, topMargin=30, bottomMargin=20,
        )
        styles = getSampleStyleSheet()
        elements = []

        title = getattr(self, 'export_title',
                        self.export_filename.replace('_', ' ').title())
        elements.append(Paragraph(title, styles['Title']))
        elements.append(Spacer(1, 10))

        data = [list(self.export_headers)]
        for obj in self._rows():
            data.append([str(v) if v is not None else '' for v in self.get_export_row(obj)])

        n_cols = len(self.export_headers)
        page_w = landscape(A4)[0] - 40
        col_w = page_w / n_cols if n_cols else page_w

        table = Table(data, colWidths=[col_w] * n_cols, repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND',    (0, 0), (-1, 0),  colors.HexColor('#343A40')),
            ('TEXTCOLOR',     (0, 0), (-1, 0),  colors.white),
            ('FONTNAME',      (0, 0), (-1, 0),  'Helvetica-Bold'),
            ('FONTSIZE',      (0, 0), (-1, 0),  10),
            ('ALIGN',         (0, 0), (-1, 0),  'CENTER'),
            ('ROWBACKGROUNDS',(0, 1), (-1, -1), [colors.white, colors.HexColor('#F2F2F2')]),
            ('FONTNAME',      (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE',      (0, 1), (-1, -1), 8),
            ('GRID',          (0, 0), (-1, -1), 0.4, colors.grey),
            ('VALIGN',        (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING',    (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))

        elements.append(table)
        doc.build(elements)

        buffer.seek(0)
        response = HttpResponse(buffer, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{self.export_filename}.pdf"'
        return response


class StaffRequiredMixin:
    """
    Mixin que verifica si el usuario es miembro del staff.
    Si no es staff, redirige con mensaje de error.
    
    Uso:
        class BrandDeleteView(LoginRequiredMixin, StaffRequiredMixin, DeleteView):
            ...
    
    ¿POR QUÉ?
    Porque solo el personal autorizado (staff) debe poder
    eliminar registros. Un usuario normal puede ver y crear,
    pero no borrar información importante del sistema.
    
    ¿CÓMO FUNCIONA?
    1. El usuario intenta acceder a una vista protegida
    2. dispatch() se ejecuta ANTES que la vista
    3. Si user.is_staff es False → redirige con mensaje de error
    4. Si user.is_staff es True → ejecuta la vista normalmente
    """

    # URL a donde redirigir si no es staff
    # Se puede sobreescribir en cada vista
    staff_redirect_url = '/'
    staff_error_message = 'You do not have permission to perform this action. Staff access required.'

    def dispatch(self, request, *args, **kwargs):
        """
        dispatch() es el primer método que se ejecuta en una CBV.
        Interceptamos aquí para verificar permisos ANTES de
        procesar la petición (GET o POST).
        """
        # Verificar si el usuario es staff
        if not request.user.is_staff:
            # Mostrar mensaje de error al usuario
            messages.error(request, self.staff_error_message)
            # Redirigir a la URL configurada
            return redirect(self.staff_redirect_url)

        # Si es staff, continuar con el flujo normal de la vista
        return super().dispatch(request, *args, **kwargs)
