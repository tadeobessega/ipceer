# IPCEER · Rubros estimados con modelo: pruebas en Julia
#
# Para cada rubro (restaurantes, educación, alquiler, expensas, hoteles, paquetes y servicios médicos)
# pronostica fuera de muestra la variación mensual del INDEC (GBA) de jul-24 a oct-26, cada mes solo con
# datos anteriores (ventana creciente), con modelos más ricos que la regresión lineal:
#
#   BSM brecha     modelo estructural (nivel local + pendiente + estacionalidad de 12 meses, filtro de
#                  Kalman) sobre la brecha rubro − resto del nivel general; pronóstico = resto + brecha.
#   BSM exógenas   modelo estructural del rubro con regresores (resto del nivel general y los del rubro:
#                  paritarias, ICL, IPCBA).
#   Red elástica   regresión penalizada (GLMNet, alfa 0,5, lambda por validación cruzada) con rezagos del
#                  rubro, mes calendario y los mismos regresores.
#   Simulación     500 escenarios del BSM brecha: probabilidad de que el rubro se acelere (Brier score).
#
# Correr en VS Code (extensión Julia) o en la terminal:  julia --project=. modelos_rubros.jl
# Entrada: datos_rubros.csv. Salida: pronosticos_julia.csv y metricas_julia.csv.

using CSV, DataFrames, Dates, Statistics, StateSpaceModels, GLMNet, Random

Random.seed!(2026)
const D = CSV.read(joinpath(@__DIR__, "datos_rubros.csv"), DataFrame; missingstring="")
D.mes = Date.(string.(D.mes))
const T0 = Date(2024, 7, 1)
const T1 = Date(2026, 10, 1)

EXOG = Dict(
    "rest" => ["resto", "alim", "s_gastro_l2"],
    "educ" => ["resto", "s_par_l1"],
    "alq"  => ["resto", "icl6"],
    "exp"  => ["resto"],
    "hot"  => ["resto"],
    "r09"  => ["resto"],
    "med"  => ["resto", "ba_med_l2"],
)
DESDE = Dict("med" => Date(2022, 5, 1), "alq" => Date(2021, 8, 1))

"Filas completas (sin faltantes) en cols, desde `ini` hasta antes de `t`."
function tramo(cols, ini, t)
    s = D[(D.mes .>= ini) .& (D.mes .< t), :]
    s[completecases(s[:, cols]), :]
end

function bsm_brecha(g, t; escenarios=0)
    s = tramo([g, "resto"], Date(2017, 1, 1), t)
    x = Float64.(s[:, g] .- s.resto)
    m = BasicStructural(x, 12)
    fit!(m)
    f = forecast(m, 1).expected_value[1][1]
    sims = escenarios > 0 ? vec(simulate_scenarios(m, 1, escenarios)[1, 1, :]) : Float64[]
    return f, sims
end

function bsm_exog(g, t)
    cols = EXOG[g]
    s = tramo([g; cols], get(DESDE, g, Date(2017, 1, 1)), t)
    fila = D[D.mes .== t, :]
    any(ismissing, Vector(fila[1, cols])) && return missing
    y = Float64.(s[:, g]); X = Matrix{Float64}(s[:, cols])
    m = BasicStructuralExplanatory(y, 12, X)
    fit!(m)
    Xn = reshape(Float64.(Vector(fila[1, cols])), 1, :)
    return forecast(m, Xn).expected_value[1][1]
end

function red_elastica(g, t)
    cols = EXOG[g]
    E = copy(D)
    E.y1 = [missing; E[1:end-1, g]]
    E.y12 = [fill(missing, 12); E[1:end-12, g]]
    for k in 2:12
        E[!, "m$k"] = Float64.(month.(E.mes) .== k)
    end
    feats = [cols; "y1"; "y12"; ["m$k" for k in 2:12]]
    s = E[(E.mes .>= get(DESDE, g, Date(2017, 1, 1))) .& (E.mes .< t), :]
    s = s[completecases(s[:, [g; feats]]), :]
    fila = E[E.mes .== t, :]
    any(ismissing, Vector(fila[1, feats])) && return missing
    X = Matrix{Float64}(s[:, feats]); y = Float64.(s[:, g])
    cv = glmnetcv(X, y; alpha=0.5, nfolds=5)
    return GLMNet.predict(cv, reshape(Float64.(Vector(fila[1, feats])), 1, :))[1]
end

filas = DataFrame(rubro=String[], mes=Date[], indec=Float64[], previo=Float64[], resto=Float64[],
                  bsm_brecha=Union{Float64,Missing}[], bsm_exog=Union{Float64,Missing}[],
                  red_elastica=Union{Float64,Missing}[], p_acelera=Union{Float64,Missing}[])
for g in ["rest", "educ", "alq", "exp", "hot", "r09", "med"]
    for t in D.mes[(D.mes .>= T0) .& (D.mes .<= T1)]
        i = findfirst(==(t), D.mes)
        (ismissing(D[i, g]) || ismissing(D[i-1, g]) || ismissing(D[i, "resto"])) && continue
        b, sims = try bsm_brecha(g, t; escenarios=500) catch; (missing, Float64[]) end
        r = D[i, "resto"]
        pb = ismissing(b) ? missing : r + b
        pa = isempty(sims) ? missing : mean(r .+ sims .> D[i-1, g])
        be = try bsm_exog(g, t) catch; missing end
        en = try red_elastica(g, t) catch; missing end
        push!(filas, (g, t, D[i, g], D[i-1, g], r, pb, be, en, pa))
    end
    println(g, ": listo")
end
CSV.write(joinpath(@__DIR__, "pronosticos_julia.csv"), filas)

acel(y, y1, p) = mean(sign.(p .- y1) .== sign.(y .- y1)) * 100
met = DataFrame(rubro=String[], modelo=String[], n=Int[], rmse=Float64[], mape=Float64[], r2=Float64[], acel=Float64[])
for g in unique(filas.rubro), mo in ["bsm_brecha", "bsm_exog", "red_elastica"]
    s = filas[(filas.rubro .== g) .& .!ismissing.(filas[:, mo]), :]
    nrow(s) < 6 && continue
    e = Float64.(s[:, mo]) .- s.indec
    z = abs.(s.indec) .>= 0.1
    push!(met, (g, mo, nrow(s), sqrt(mean(e .^ 2)), mean(abs.(e[z]) ./ abs.(s.indec[z])) * 100,
                1 - sum(e .^ 2) / sum((s.indec .- mean(s.indec)) .^ 2), acel(s.indec, s.previo, Float64.(s[:, mo]))))
end
for g in unique(filas.rubro)
    s = filas[(filas.rubro .== g) .& .!ismissing.(filas.p_acelera), :]
    real = Float64.(s.indec .> s.previo)
    push!(met, (g, "brier_simulacion", nrow(s), mean((s.p_acelera .- real) .^ 2), NaN, NaN,
                mean((s.p_acelera .> 0.5) .== (real .> 0.5)) * 100))
end
CSV.write(joinpath(@__DIR__, "metricas_julia.csv"), met)
show(met; allrows=true)
