// =============================================================================
// organizations-region — compatible con Dataflows Gen1 (Power BI Pro)
// =============================================================================
// CAMBIOS PARA COMPATIBILIDAD GEN1:
//   1. Se eliminó la referencia a #"resources-usage-base-2026" (tabla calculada
//      no soportada en Dataflows Gen1).  La lista de organizaciones ahora se
//      deriva directamente de la tabla de mapeo embebida, que es la única fuente
//      de verdad necesaria para producir este catálogo.
//   2. Se reemplazó Table.NestedJoin + Table.ExpandTableColumn por una tabla
//      embebida directa (#table), eliminando cualquier dependencia entre queries
//      dentro del dataflow.
//   3. Todos los pasos son auto-contenidos: no hay referencias externas ni a
//      otras queries del dataflow ni a tablas calculadas de Power BI Desktop.
// =============================================================================
let
    // -------------------------------------------------------------------------
    // PASO 1 — Definir la tabla de mapeo organización → región de forma
    // embebida (self-contained).  Sin dependencia a tabla calculada externa.
    // -------------------------------------------------------------------------
    MapeoRegion = #table(
        type table [organizacion = text, region = text],
        {
            {"emtelco10",   "us-east-1"    },
            {"emtelco12",   "us-east-1"    },
            {"emtelco13",   "us-east-1"    },
            {"emtelco14",   "us-east-1"    },
            {"emtelco15",   "us-east-1"    },
            {"emtelco16",   "us-east-1"    },
            {"emtelco17",   "us-east-1"    },
            {"emtelco20",   "ca-central-1" },
            {"emtelco21",   "ca-central-1" },
            {"emtelco22",   "us-east-1"    },
            {"emtelco4",    "us-east-1"    },
            {"emtelco6",    "us-east-1"    },
            {"emtelco8",    "us-east-1"    },
            {"emtelco9",    "us-east-1"    },
            {"emtelcosas",  "ca-central-1" }
        }
    ),

    // -------------------------------------------------------------------------
    // PASO 2 — Garantizar unicidad de organizaciones.
    // (En la tabla embebida ya no deben existir duplicados, pero se aplica
    // Table.Distinct por coherencia con la lógica original.)
    // -------------------------------------------------------------------------
    UniqueOrgs = Table.Distinct(MapeoRegion, {"organizacion"}),

    // -------------------------------------------------------------------------
    // PASO 3 — Ordenar alfabéticamente por organización (mismo comportamiento
    // que el script original).
    // -------------------------------------------------------------------------
    Sorted = Table.Sort(UniqueOrgs, {{"organizacion", Order.Ascending}}),

    // -------------------------------------------------------------------------
    // PASO 4 — Manejar posibles errores en la columna region → null.
    // Nota: los tipos ya están garantizados por la definición `type table` del
    // PASO 1, por lo que no se requiere Table.TransformColumnTypes adicional.
    // Table.ReplaceErrorValues se mantiene como guarda defensiva para el caso
    // en que un editor futuro agregue filas manualmente con valores inválidos o
    // faltantes en la columna region.
    // -------------------------------------------------------------------------
    Result = Table.ReplaceErrorValues(Sorted, {{"region", null}})
in
    Result
