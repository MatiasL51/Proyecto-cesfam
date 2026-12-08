import re
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import DerivacionOIRS, DocumentoRespaldo, Establecimiento, PerfilFuncionario, SolicitudOIRS


def validar_rut_chileno(rut_valor):
    """Valida formato y dígito verificador del RUT chileno y retorna formato '12345678-9'."""
    if not rut_valor:
        return ''

    limpio = re.sub(r'[^0-9kK]', '', rut_valor).upper()
    if len(limpio) < 2:
        raise forms.ValidationError('Ingrese un RUT válido (ej. 12345678-9).')

    cuerpo, dv = limpio[:-1], limpio[-1]
    if not cuerpo.isdigit():
        raise forms.ValidationError('El cuerpo del RUT debe contener solo dígitos.')

    suma = 0
    multiplicador = 2
    for digito in reversed(cuerpo):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1

    resto = 11 - (suma % 11)
    if resto == 11:
        dv_esperado = '0'
    elif resto == 10:
        dv_esperado = 'K'
    else:
        dv_esperado = str(resto)

    if dv != dv_esperado:
        raise forms.ValidationError('El dígito verificador del RUT no es válido.')

    return f"{cuerpo}-{dv}"


MENSAJES_OBLIGATORIOS_ES = {
    'required': 'Este campo es obligatorio.',
    'invalid': 'Ingrese un valor válido.',
    'max_length': 'Se ha superado el máximo de caracteres permitidos.',
}


class RegistroFuncionarioForm(UserCreationForm):
    """Formulario de registro de cuenta y perfil base de funcionario (Vista 1)."""

    first_name = forms.CharField(
        label='Nombres',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Andrés Lientur'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    last_name = forms.CharField(
        label='Apellidos',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Hormazábal Fuentes'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    email = forms.EmailField(
        label='Correo electrónico',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'usuario@saludpadrelascasas.cl'}),
        error_messages={
            **MENSAJES_OBLIGATORIOS_ES,
            'invalid': 'Ingrese un correo electrónico válido.',
        },
    )
    rut = forms.CharField(
        label='RUT',
        max_length=12,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. 12345678-9'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    establecimiento = forms.ModelChoiceField(
        label='Establecimiento',
        queryset=Establecimiento.objects.filter(activo=True),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    unidad_cargo = forms.CharField(
        label='Unidad o cargo',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Mesón OIRS / SOME'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['establecimiento'].queryset = Establecimiento.objects.filter(activo=True)
        self.fields['username'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Nombre de usuario'})
        self.fields['password1'].widget.attrs.update({'class': 'form-control'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control'})

    def clean_rut(self):
        rut = validar_rut_chileno(self.cleaned_data.get('rut', ''))
        if PerfilFuncionario.objects.filter(rut=rut).exists():
            raise forms.ValidationError('Ya existe un perfil registrado con este RUT.')
        return rut

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Este correo electrónico ya se encuentra registrado.')
        return email


class SolicitudOIRSForm(forms.ModelForm):
    """Formulario de ingreso de solicitudes OIRS (Vista 5)."""

    class Meta:
        model = SolicitudOIRS
        fields = [
            'nombre',
            'apellido_paterno',
            'apellido_materno',
            'rut',
            'local_atencion',
            'motivo',
            'detalle',
            'correo_electronico',
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Juan'}),
            'apellido_paterno': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Pérez'}),
            'apellido_materno': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. González'}),
            'rut': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. 12345678-9'}),
            'local_atencion': forms.Select(attrs={'class': 'form-select'}),
            'motivo': forms.Select(attrs={'class': 'form-select'}),
            'detalle': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 4,
                    'maxlength': '500',
                    'placeholder': 'Escriba su mensaje aquí (máximo 500 caracteres)...',
                }
            ),
            'correo_electronico': forms.EmailInput(
                attrs={'class': 'form-control', 'placeholder': 'correo@ejemplo.com'}
            ),
        }
        error_messages = {
            'nombre': MENSAJES_OBLIGATORIOS_ES,
            'apellido_paterno': MENSAJES_OBLIGATORIOS_ES,
            'apellido_materno': MENSAJES_OBLIGATORIOS_ES,
            'rut': MENSAJES_OBLIGATORIOS_ES,
            'local_atencion': MENSAJES_OBLIGATORIOS_ES,
            'motivo': MENSAJES_OBLIGATORIOS_ES,
            'detalle': {
                **MENSAJES_OBLIGATORIOS_ES,
                'max_length': 'El detalle no puede superar los 500 caracteres.',
            },
            'correo_electronico': {
                **MENSAJES_OBLIGATORIOS_ES,
                'invalid': 'Ingrese un correo electrónico válido.',
            },
        }

    def clean_nombre(self):
        return (self.cleaned_data.get('nombre') or '').strip()

    def clean_apellido_paterno(self):
        return (self.cleaned_data.get('apellido_paterno') or '').strip()

    def clean_apellido_materno(self):
        return (self.cleaned_data.get('apellido_materno') or '').strip()

    def clean_correo_electronico(self):
        return (self.cleaned_data.get('correo_electronico') or '').strip().lower()

    def clean_rut(self):
        rut = validar_rut_chileno(self.cleaned_data.get('rut', ''))
        if not rut:
            raise forms.ValidationError('Este campo es obligatorio.')
        return rut

    def clean_detalle(self):
        detalle = (self.cleaned_data.get('detalle') or '').strip()
        if not detalle:
            raise forms.ValidationError('Este campo es obligatorio.')
        if len(detalle) > 500:
            raise forms.ValidationError('El detalle no puede superar los 500 caracteres.')
        return detalle


class DerivacionOIRSForm(forms.ModelForm):
    """Formulario de derivación interna a unidad o referente (Vista 6)."""

    nuevo_estado = forms.ChoiceField(
        label='Estado del caso',
        choices=[
            ('en_analisis', 'En Análisis'),
            ('derivada', 'Derivada'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = DerivacionOIRS
        fields = ['unidad_destino', 'referente_asignado', 'observacion']
        widgets = {
            'unidad_destino': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej. SOME, Dirección CESFAM, Unidad Dental',
                }
            ),
            'referente_asignado': forms.Select(attrs={'class': 'form-select'}),
            'observacion': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'Indique antecedentes o instrucción para la derivación...',
                }
            ),
        }
        error_messages = {
            'unidad_destino': MENSAJES_OBLIGATORIOS_ES,
            'observacion': MENSAJES_OBLIGATORIOS_ES,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'referente_asignado' in self.fields:
            self.fields['referente_asignado'].queryset = User.objects.filter(is_active=True).order_by('username')

    def clean_unidad_destino(self):
        return (self.cleaned_data.get('unidad_destino') or '').strip()

    def clean_observacion(self):
        return (self.cleaned_data.get('observacion') or '').strip()


class CierreSolicitudOIRSForm(forms.ModelForm):
    """Formulario de emisión de respuesta oficial y cierre de caso (Vista 7)."""

    confirmar_cierre = forms.BooleanField(
        required=True,
        label='Confirmo emitir la respuesta oficial y bloquear la solicitud para auditoría.',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        error_messages={'required': 'Debe confirmar el cierre oficial para bloquear el registro.'},
    )

    class Meta:
        model = SolicitudOIRS
        fields = ['respuesta_oficial', 'medio_notificacion']
        widgets = {
            'respuesta_oficial': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 5,
                    'placeholder': 'Redacte la respuesta oficial entregada al usuario...',
                }
            ),
            'medio_notificacion': forms.Select(attrs={'class': 'form-select'}),
        }
        error_messages = {
            'respuesta_oficial': MENSAJES_OBLIGATORIOS_ES,
            'medio_notificacion': MENSAJES_OBLIGATORIOS_ES,
        }

    def clean_respuesta_oficial(self):
        texto = (self.cleaned_data.get('respuesta_oficial') or '').strip()
        if len(texto) < 10:
            raise forms.ValidationError('La respuesta oficial debe tener al menos 10 caracteres.')
        return texto


class DocumentoRespaldoForm(forms.ModelForm):
    """Formulario de carga y metadatos de documentos digitalizados (Vista 8)."""

    class Meta:
        model = DocumentoRespaldo
        fields = ['tipo_documento', 'titulo', 'archivo']
        widgets = {
            'tipo_documento': forms.Select(attrs={'class': 'form-select'}),
            'titulo': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'Ej. Formulario OIRS firmado folio 00012'}
            ),
            'archivo': forms.ClearableFileInput(
                attrs={'class': 'form-control', 'accept': '.pdf,.jpg,.jpeg,.png'}
            ),
        }
        error_messages = {
            'tipo_documento': MENSAJES_OBLIGATORIOS_ES,
            'titulo': MENSAJES_OBLIGATORIOS_ES,
            'archivo': MENSAJES_OBLIGATORIOS_ES,
        }

    def clean_titulo(self):
        return (self.cleaned_data.get('titulo') or '').strip()

    def clean_archivo(self):
        archivo = self.cleaned_data.get('archivo')
        if archivo:
            max_bytes = 10 * 1024 * 1024  # 10 MB
            if archivo.size > max_bytes:
                raise forms.ValidationError('El archivo no debe superar los 10 MB.')
            nombre = archivo.name.lower()
            if not nombre.endswith(('.pdf', '.jpg', '.jpeg', '.png')):
                raise forms.ValidationError('Solo se permiten archivos PDF o imágenes (JPG, PNG).')
        return archivo


class EncuestaSatisfaccionForm(forms.Form):
    """Formulario de encuesta anónima de satisfacción usuaria (Vista 9)."""

    ESCALA_CHOICES = [
        (5, '5 - Muy satisfecho / Excelente'),
        (4, '4 - Satisfecho / Bueno'),
        (3, '3 - Regular'),
        (2, '2 - Insatisfecho / Deficiente'),
        (1, '1 - Muy insatisfecho'),
    ]

    establecimiento = forms.ChoiceField(
        label='Establecimiento de salud',
        choices=SolicitudOIRS.LOCAL_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    tiempo_espera = forms.TypedChoiceField(
        label='Evaluación de tiempos de espera',
        choices=ESCALA_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    trato_recibido = forms.TypedChoiceField(
        label='Evaluación del trato recibido',
        choices=ESCALA_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    resolutividad = forms.TypedChoiceField(
        label='Evaluación de resolutividad',
        choices=ESCALA_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages=MENSAJES_OBLIGATORIOS_ES,
    )
    comentario_opcional = forms.CharField(
        label='Comentario adicional (anónimo)',
        required=False,
        max_length=300,
        widget=forms.Textarea(
            attrs={
                'class': 'form-control',
                'rows': 3,
                'maxlength': '300',
                'placeholder': 'Opcional: observaciones sobre su atención...',
            }
        ),
    )

    def clean_comentario_opcional(self):
        return (self.cleaned_data.get('comentario_opcional') or '').strip()