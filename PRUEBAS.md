# Registro de pruebas SmartPass 360

**Automáticas** = `python -m pytest pruebas -v` (24 pruebas, con MongoDB simulado en memoria).
**Manual** = debe hacerse con la URL de Render y MongoDB Atlas; anota fecha, resultado y evidencia.

| ID | Prueba | Resultado esperado | Automática | Manual (Render + Atlas) |
|---|---|---|---|---|
| T01 | Reserva correcta | Guarda ACTIVO y entrega pase | ✅ `test_T01…` | ☐ revisar el documento en Atlas |
| T02 | Datos incompletos | Rechaza con mensaje claro | ✅ `test_T02…` | ☐ |
| T03 | Mascota no disponible | No crea reserva inválida | ✅ `test_T03…`, doble reserva | ☐ |
| T04 | Primer escaneo | Acepta y cambia a UTILIZADO | ✅ `test_T04…` | ☐ |
| T05 | Segundo escaneo | Rechaza y conserva la primera hora | ✅ `test_T05…` + 8 escaneos simultáneos | ☐ |
| T06 | Token inexistente | PASE NO ENCONTRADO | ✅ `test_T06…` | ☐ |
| T07 | Pase vencido | Rechaza como VENCIDO | ✅ `test_T07…` | ☐ (cambiar `vence_en` en Atlas) |
| T08 | Pase cancelado | Rechaza sin modificarlo | ✅ `test_T08…` | ☐ |
| T09 | Cámara denegada | Permite escribir folio / explica cómo habilitar | ❌ no automatizable | ☐ |
| T10 | Sin internet | Muestra pantalla sin conexión | Solo revisa que `/offline` y el SW existan | ☐ modo avión en el celular |
| T11 | Vista móvil | Sin texto cortado ni scroll horizontal | Revisado con capturas a 390 px | ☐ en tu celular |
| T12 | Versión publicada | Funciona con Atlas y conserva datos | ❌ | ☐ |

Evidencia pendiente para el video (1–3 min): crear reserva → mostrar el documento en Atlas → escanear → ver el cambio → escanear otra vez (rechazo).
