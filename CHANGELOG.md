# Registro de cambios

Lo escribe release-please a partir de los commits: las funcionalidades, las correcciones, el rendimiento y las reversiones. Cada versión tiene su tag y su Release firmada en GitHub ([ADR-0048](docs/adr/0048-versiones-con-release-please.md)).

## [1.1.2](https://github.com/MerAtim/Rinde/compare/v1.1.1...v1.1.2) (2026-12-31)


### Correcciones

* **auth:** distinguir a cada visitante por su dirección real ([e2344f9](https://github.com/MerAtim/Rinde/commit/e2344f9130425b850d4815ec39eaab0845571396))
* **deps:** corregir ws y js-yaml por vulnerabilidades ([117be5c](https://github.com/MerAtim/Rinde/commit/117be5c5c896ad28861a313bec66e27c07b7a1c7))

## [1.1.1](https://github.com/MerAtim/Rinde/compare/v1.1.0...v1.1.1) (2026-12-30)


### Correcciones

* **auth:** contar los límites por bloque /64 en IPv6 ([0b2c7cd](https://github.com/MerAtim/Rinde/commit/0b2c7cd3ae1c4b42785b5431d1ddd47e44a3170d))

## [1.1.0](https://github.com/MerAtim/Rinde/compare/v1.0.0...v1.1.0) (2026-12-30)


### Funcionalidades

* **auth:** limitar a 20 por día los códigos equivocados ([5290920](https://github.com/MerAtim/Rinde/commit/5290920a34edd75fb193a2a9224081b16997c038))


### Correcciones

* **deps:** corregir minimatch por una vulnerabilidad ([1efe7aa](https://github.com/MerAtim/Rinde/commit/1efe7aa88a5389697494e3bb38db8f690e26640f))

## 1.0.0 (2026-12-23)


### Funcionalidades

* primera versión numerada, con todas las fases del roadmap en producción ([6b52c11](https://github.com/MerAtim/Rinde/commit/6b52c1130605d3b3c354c223fb6a516615113a61))

## 0.1.0

Versión de trabajo, desplegada en forma continua antes de numerar las versiones y sin tag. Reúne todas las fases del [roadmap](docs/roadmap.md); el detalle está en el historial de commits y en los [ADR](docs/adr/README.md).
