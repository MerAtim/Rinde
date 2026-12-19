# Imagen de Playwright donde corren las pruebas de la CI (ADR-0019, ADR-0041).
# No se construye: la CI lee esta línea FROM y usa la imagen tal cual. Vive en
# un Dockerfile porque es el formato que Dependabot sabe actualizar, con versión
# y digest, en el mismo PR que sube @playwright/test.
FROM mcr.microsoft.com/playwright:v1.66.1-noble@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
