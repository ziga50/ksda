import time
import datetime
import arcpy

start = time.time()
sedaj = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())

# Nastavimo workspace
arcpy.env.workspace = r"C:\Users\zoblak\Documents\projects\Komunala_Ajdovscina\PostgreSQL-pgsql02-mlovenjak(zoblak).sde"

## Pridobimo leto
year = datetime.date.today().year
print(f"letošnje leto je: {year}")

## Pridobimo tekoči in pretekli mesec
current_month = datetime.datetime.now().month
print(f"sedanji mesec je: {current_month}")
prejsnji_mesec = current_month - 1
print(f"pretekli mesec je: {prejsnji_mesec}")

# prvi dan v mesecu
input_dt = datetime.datetime.today()  ## Pridobimo današnji datum
res = input_dt.replace(day=1)
datum_prvi = str(year)+"-"+"0"+str(prejsnji_mesec)+"-"+"01"
print(f"datum prvega dne v mesecu je: {datum_prvi}")

## Selekcioniramo vožnje v preteklem mesecu in izpišemo število voženj v tem obdopbju
tabela_mesec = arcpy.management.SelectLayerByAttribute("mlovenjak.zoblak.gps_data_point2line_diss_tabela", "NEW_SELECTION", 
                                        f"start_time_2plus >= timestamp '{datum_prvi} 00:00:00' And end_time_2plus <= timestamp '{res.date()} 00:00:00'")
rezultat = arcpy.management.GetCount(tabela_mesec)
count = int(rezultat[0])

meseci =("nic","Januar", "Februar", "Marec", "April", 
 "Maj","Junij", "Julij","Avgust","September","Oktober","November", "December")
d = datetime.date.today()
pretekli_mesec = meseci[d.month - 1]

# Izpisemo število voženj v preteklem mesecu
print(f'število voženj v mesecu {pretekli_mesec} je {count}')
# Selekcionirane vožnje izvozimo v memory FC
arcpy.conversion.ExportTable(tabela_mesec, r"memory\tabela_mesec")

# Izracunamo vsoto tehtnice, dolzino voznje, skupni cas
arcpy.analysis.Statistics(
    in_table=r"memory\tabela_mesec",
    out_table=r"memory\tabela_mesec_sumarrized",
    statistics_fields="rezultat_tehtnice_int SUM;dolzina_voznje SUM;skupni_cas SUM",
    case_field=["tip_odpadka"]
)

## Izracunamo leto v stolpcu leto
arcpy.management.CalculateField(
    in_table=r"memory\tabela_mesec_sumarrized",
    field="leto",
    expression=year,
    expression_type="PYTHON3",
    code_block="",
    field_type="SHORT",
    enforce_domains="NO_ENFORCE_DOMAINS"
)

## Dodamo stolpec mesec
arcpy.management.AddField(
    in_table=r"memory\tabela_mesec_sumarrized",
    field_name="mesec",
    field_type="TEXT",
    field_precision=None,
    field_scale=None,
    field_length=None,
    field_alias="",
    field_is_nullable="NULLABLE",
    field_is_required="NON_REQUIRED",
    field_domain=""
)

slovar_meseci = {
    "Januar": 1,
    "Februar": 2,
    "Marec": 3,
    "April": 4,
    "Maj": 5,
    "Junij": 6,
    "Julij": 7,
    "Avgust": 8,
    "September": 9,
    "Oktober": 10,
    "November": 11,
    "December": 12
}
with arcpy.da.UpdateCursor(r"memory\tabela_mesec_sumarrized", ["mesec"]) as cursor:
    for row in cursor:
        for ime_meseca, stevilka_meseca in slovar_meseci.items():
            if stevilka_meseca == prejsnji_mesec:
                row[0] = ime_meseca
                cursor.updateRow(row)
                break

# Export tabele v primer_porocila2
if arcpy.Exists("primer_porocila2"):
    print("poročilo že obstaja")
else:    
    fm = arcpy.FieldMappings()

    # tip_odpadka
    f_tip = arcpy.FieldMap()
    f_tip.addInputField(r"memory\tabela_mesec_sumarrized", "tip_odpadka")
    out = f_tip.outputField
    out.name = "tip_odpadka"
    out.aliasName = "Tip odpadka"
    f_tip.outputField = out
    fm.addFieldMap(f_tip)

    # FREQUENCY
    f_freq = arcpy.FieldMap()
    f_freq.addInputField(r"memory\tabela_mesec_sumarrized", "FREQUENCY")
    out = f_freq.outputField
    out.name = "FREQUENCY"
    out.aliasName = "Število voženj"
    f_freq.outputField = out
    fm.addFieldMap(f_freq)

    # SUM_rezultat_tehtnice_int
    f_tehtnica = arcpy.FieldMap()
    f_tehtnica.addInputField(r"memory\tabela_mesec_sumarrized", "SUM_rezultat_tehtnice_int")
    out = f_tehtnica.outputField
    out.name = "rezultat_tehtnice_int"
    out.aliasName = "Rezultat tehtnice"
    f_tehtnica.outputField = out
    fm.addFieldMap(f_tehtnica)

    # SUM_dolzina_voznje
    f_dolzina = arcpy.FieldMap()
    f_dolzina.addInputField(r"memory\tabela_mesec_sumarrized", "SUM_dolzina_voznje")
    out = f_dolzina.outputField
    out.name = "dolzina_voznje"
    out.aliasName = "Dolžina vožnje"
    f_dolzina.outputField = out
    fm.addFieldMap(f_dolzina)

    # SUM_skupni_cas
    f_cas = arcpy.FieldMap()
    f_cas.addInputField(r"memory\tabela_mesec_sumarrized", "SUM_skupni_cas")
    out = f_cas.outputField
    out.name = "skupni_cas"
    out.aliasName = "Skupni čas"
    f_cas.outputField = out
    fm.addFieldMap(f_cas)

    # leto
    f_leto = arcpy.FieldMap()
    f_leto.addInputField(r"memory\tabela_mesec_sumarrized", "leto")
    out = f_leto.outputField
    out.name = "leto"
    out.aliasName = "leto"
    f_leto.outputField = out
    fm.addFieldMap(f_leto)

    # Mesec
    f_mesec = arcpy.FieldMap()
    f_mesec.addInputField(r"memory\tabela_mesec_sumarrized", "mesec")
    out = f_mesec.outputField
    out.name = "mesec"
    out.aliasName = "mesec"
    f_mesec.outputField = out
    fm.addFieldMap(f_mesec)

    # Export
    arcpy.conversion.ExportTable(
        in_table=r"memory\tabela_mesec_sumarrized",
        out_table="primer_porocila2",
        field_mapping=fm
    )

source_table = r"memory\tabela_mesec_sumarrized"
target_table = "primer_porocila2"

field_mappings = arcpy.FieldMappings()

# Pomembno: najprej dodaj ciljno tabelo
field_mappings.addTable(target_table)

preslikave = {
    "tip_odpadka": "tip_odpadka",
    "FREQUENCY": "frequency",
    "SUM_rezultat_tehtnice_int": "rezultat_tehtnice_int",
    "SUM_dolzina_voznje": "dolzina_voznje",
    "SUM_skupni_cas": "skupni_cas",
    "leto": "leto",
    "mesec": "mesec"
}

for source_field, target_field in preslikave.items():
    index = field_mappings.findFieldMapIndex(target_field)

    if index == -1:
        raise ValueError(
            f"Ciljno polje '{target_field}' ne obstaja v tabeli {target_table}."
        )

    field_map = field_mappings.getFieldMap(index)
    field_map.addInputField(source_table, source_field)
    field_mappings.replaceFieldMap(index, field_map)

arcpy.management.Append(
    inputs=source_table,
    target=target_table,
    schema_type="NO_TEST",
    field_mapping=field_mappings,
    subtype="",
    expression="",
    match_fields=None,
    update_geometry="NOT_UPDATE_GEOMETRY",
    enforce_domains="NO_ENFORCE_DOMAINS",
    feature_service_mode="USE_FEATURE_SERVICE_MODE"
)

print("Append narejen")

end = time.time()
print(f"skript končan v {end - start} sekundah in zagnan ob {sedaj} (UTC)")