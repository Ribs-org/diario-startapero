---
titulo: Google encontró una puerta trasera que pasó un año escondida en un programa de Debian y Ubuntu 26.10
bajada: Está en anacron, un programa que ejecuta tareas programadas en Linux. Ya hay versión corregida. Ni Debian estable ni las versiones LTS de Ubuntu están afectadas.
seccion: ciberseguridad
fecha: 2026-12-27
fuente: Reporte de Google Security en la lista oss-security (23 de diciembre de 2026) | https://www.openwall.com/lists/oss-security/2026/12/24/12
fuente: Respuesta del equipo de seguridad de Debian (24 de diciembre de 2026) | https://www.openwall.com/lists/oss-security/2026/12/24/20
fuente: Ficha de Debian para CVE-2026-159651 | https://security-tracker.debian.org/tracker/CVE-2026-159651
fuente: Ficha de Ubuntu para CVE-2026-159651 (25 de diciembre de 2026) | https://ubuntu.com/security/CVE-2026-159651
fuente: Aviso de seguridad USN-9926-1 de Ubuntu (25 de diciembre de 2026) | https://ubuntu.com/security/notices/USN-9926-1
---
Un equipo de seguridad de Google descubrió código malicioso escondido en **anacron**, un programa de Linux que ejecuta tareas programadas con permisos de administrador. Entró en diciembre de 2025, dentro de un cambio que decía corregir un error, y nadie lo notó durante un año. La falla lleva el código **CVE-2026-159651** y Ubuntu la califica como alta, con 7,0 de 10.

## A quién afecta

| Sistema | Estado |
|---|---|
| Ubuntu 26.10 | Afectado. Corregido en la versión 2.3-50ubuntu1.1 |
| Debian testing y unstable | Afectados. Corregidos en la versión 2.3-53.1 |
| Ubuntu LTS, incluida la 26.04 | No afectado |
| Debian 12 y 13 | No afectado |

Las versiones con el código malicioso van de la 2.3-46 a la 2.3-53.

## Qué permite

Quien conozca la clave puede tomar el control completo del equipo. El código busca un archivo de 4 KB en la carpeta temporal y, si calza con una huella exacta, lo ejecuta como administrador.

Hay dos límites. El atacante necesita poder crear archivos en ese equipo, así que no puede entrar directo desde internet. Y solo sirve un archivo en particular, que probablemente conoce solo quien escribió el código, según la descripción oficial de la falla. Google no sabe qué contiene ese archivo.

Ninguna de las fuentes oficiales que revisamos informa de ataques reales con esta puerta trasera. Tampoco los descartan.

## Qué hacer

1. **Mira tu versión.** En una terminal, `dpkg -l anacron`. Si no aparece instalado, no te afecta.
2. **Si tienes una versión afectada, actualiza el sistema.** Ubuntu indica que la actualización normal basta: `sudo apt update` y después `sudo apt upgrade`.

## Por qué importa

El cambio malicioso arreglaba un error que había reportado la misma persona que lo escribió, según Google. Es una forma de ataque a la cadena de suministro: en vez de atacar a cada empresa, se contamina un programa que muchas instalan confiando en su origen.

Para una startup, la lección práctica es usar Debian estable o Ubuntu LTS en sus servidores. Ahí no llegó el código malicioso.
