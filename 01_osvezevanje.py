import arcpy
import os
import csv
import pandas as pd
from datetime import timedelta

arcpy.env.overwriteOutput = True # Overwrite po defaultu

## NASTAVIMO POTI IN KONEKCIJO DO PODATKOV (survey in gps data)
# os pot do delovne mape
pot_mapa = r"C:\Users\zoblak\Documents\projects\Komunala_Ajdovscina"
# os pot do csv-ja z podatki o tezi kamiona
csv_teza = os.path.join(pot_mapa,"KopijaTARA_vozil.csv")
# ime konekcije
ime_konekcije = "PostgreSQL-pgsql02-mlovenjak(zoblak).sde"
# pot do sde
sde_connection = os.path.join(pot_mapa,ime_konekcije)
# List feature classes in the database
arcpy.env.workspace = sde_connection
fcji = arcpy.ListFeatureClasses()

if not fcji:
    print("ni feature classov")
else:
    for fc in fcji:
        print(f"v bazi je feature class: {fc}")

## EXCEL DATOTEKO Z PODATKI O TEŽI KAMIONA PRETVORIMO V CSV
## V REGISTRSKI ŠTEVILKI DODAMO "-", NPR. GO FR 312' -> 'GO FR-312
INPUT_FILE = csv_teza
OUTPUT_FILE = os.path.join(pot_mapa,"KopijaTARA_vozil2.csv")
COLUMN = "sifvozil_registrska"
DELIMITER = ";"

def fix_value(value):
    """Replace the last space with a hyphen: 'GO FR 312' -> 'GO FR-312'."""
    if value and " " in value:
        head, _, tail = value.rpartition(" ")
        return f"{head}-{tail}"
    return value

with open(INPUT_FILE, newline="", encoding="utf-8-sig") as f_in:
    reader = csv.DictReader(f_in, delimiter=DELIMITER)
    fieldnames = reader.fieldnames
    rows = list(reader)

if COLUMN not in fieldnames:
    raise SystemExit(f"Column '{COLUMN}' not found. Available: {fieldnames}")

for row in rows:
    row[COLUMN] = fix_value(row[COLUMN])

with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f_out:
    writer = csv.DictWriter(f_out, fieldnames=fieldnames, delimiter=DELIMITER)
    writer.writeheader()
    writer.writerows(rows)
print(f"Zapisano {len(rows)} vrstic v {OUTPUT_FILE}")

## USTVARJEN CSV PRETVORIMO V PYTOHON SLOVAR
with open(os.path.join(pot_mapa,"KopijaTARA_vozil2.csv"), mode="r", newline="", encoding="utf-8") as infile:
    reader = csv.reader(infile, delimiter=";")
    next(reader, None)  # preskoci glavo

    slovar_csv = {
        row[1].strip(): row[2].strip()
        for row in reader
        if len(row) > 2 and row[1].strip() and row[2].strip()
    }

##DOLOCIMO KATERE SLOJE GLEDAMO
gps_data_prva = "mlovenjak.zoblak.gis_gis_device_positions_history"
survey_prva = "mlovenjak.zoblak.survey_13_07"
## preverimo kateri stolpci so v survey
stolpci_survey = [f.name for f in arcpy.ListFields(survey_prva)]
print(f"stolpci v survey so: {stolpci_survey}")
# Exportamo survey v memory
arcpy.conversion.ExportFeatures(survey_prva, r"memory\survey_prva")

## Na podatke iz surveya dodamo + 2 uri za zacetek in konec
arcpy.management.CalculateField(
    in_table=r"memory\survey_prva",
    field="start_time_2plus",
    expression="add_2h(!start_time!)",
    expression_type="PYTHON3",
    code_block="""
from datetime import timedelta
def add_2h(value):
    if value is None:
        return None
    return value + timedelta(hours=2)
""",
    field_type="DATE",
    enforce_domains="NO_ENFORCE_DOMAINS"
)

arcpy.management.CalculateField(
    in_table=r"memory\survey_prva",
    field="end_time_2plus",
    expression="add_2h(!end_time!)",
    expression_type="PYTHON3",
    code_block="""
from datetime import timedelta
def add_2h(value):
    if value is None:
        return None
    return value + timedelta(hours=2)
""",
    field_type="DATE",
    enforce_domains="NO_ENFORCE_DOMAINS"
)


## Izbor datuma 8. maj iz sloja survey
## Lahko je poljuben datum
## Selekcijo surveya exportamo v memory
survey_prva_selekcija = arcpy.management.SelectLayerByAttribute(r"memory\survey_prva", "NEW_SELECTION", 
                                        "start_time_2plus >= timestamp '2026-06-01 00:00:00' And end_time_2plus <= timestamp '2026-07-01 00:00:00'")
arcpy.conversion.ExportFeatures(survey_prva_selekcija, r"memory\survey_prva_selekcija")

## Izbor registrske številke in datuma 8. maj iz sloja device_positions_history
## Lahko je poljuben datum
## Selekcijo iz gps exportamo v memory
gps_data_prva_selekcija = arcpy.management.SelectLayerByAttribute(gps_data_prva, "NEW_SELECTION", 
                                        "timegps >= timestamp '2026-06-01 00:00:00' And timegps <= timestamp '2026-07-01 00:00:00'")
arcpy.conversion.ExportFeatures(gps_data_prva_selekcija, r"memory\gps_data_prva_selekcija")
print("Obe selekciji sta exportirani v memory")

## Za vsak GlobalID v sloju survey določimo začetek in konec poti
slovar_survey_global_id = {}

with arcpy.da.SearchCursor(r"memory\survey_prva_selekcija", ["GLOBALID", "registrska_tablica", "start_time_2plus", "End_time_2plus"]) as cursor:
    for row in cursor:
        slovar_survey_global_id[row[0]] = (row[1], row[2], row[3])

gps_data_prva_selekcija_stolpci = [f.name for f in arcpy.ListFields(gps_data_prva_selekcija)]

## K sloju device_positions_history dodamo stolpec survery_global_id v katerega bomo prenesli GlobalID iz sloja survey
x = False
gps_data_prva_selekcija_stolpci = [f.name for f in arcpy.ListFields(r"memory\gps_data_prva_selekcija")]
for stolpci in gps_data_prva_selekcija_stolpci:
    if stolpci == "survey_global_id":
        x = True
if x != True:
    arcpy.management.AddField(
        in_table=gps_data_prva_selekcija, ## Vstavi sloj gis_gis_device_positions_history
        field_name="survey_global_id",
        field_type="GUID",
        field_precision=None,
        field_scale=None,
        field_length=None,
        field_alias="",
        field_is_nullable="NULLABLE",
        field_is_required="NON_REQUIRED",
        field_domain=""
    )
print("K sloju device_positions_history je bil dodan oz. že obstaja stolpec survey_global_id")

## Tu določimo kateri temigps pripadajo kateri trasi
## Vsak vnos v sloju survey ima zacetek in konec
## Znotraj tega casovnega okna je ista trasa

for global_id, (registrska, zacetek, konec) in slovar_survey_global_id.items():
    slovar_survey_global_id[global_id] = [registrska, zacetek, konec, []]

posodobljene_vrstice = 0

with arcpy.da.UpdateCursor(
    r"memory\gps_data_prva_selekcija",
    ["id_registrske", "timegps", "survey_global_id"]
) as cursor:

    for row in cursor:
        registrska_tablica = row[0]
        timegps = row[1]

        for global_id, (registrska, zacetek, konec, casi) in slovar_survey_global_id.items():
            if registrska == registrska_tablica and zacetek < timegps < konec:
                row[2] = global_id
                posodobljene_vrstice +=1
                cursor.updateRow(row)
                break
print(f"Posodobljenih vrstic v sloju memory\gps_data_prva_selekcija: {posodobljene_vrstice}")

## Naredimo Points to line iz selekcioniranih gps točk
# Izberemo katere stolpce želimo prenesti (transfer fields)
transfer_fields = [
    "run_date",
    "id_registrske",
    "vozilo_tip",
    "distance",
    "device_id",
    "timegps",
]
gps_data_prva_selekcija_point2line = arcpy.management.PointsToLine(
    Input_Features=r"memory\gps_data_prva_selekcija",
    Output_Feature_Class=r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    Line_Field="survey_global_id",
    Sort_Field="timegps",
    Close_Line="NO_CLOSE",
    Line_Construction_Method="TWO_POINT",
    Attribute_Source="START",
    Transfer_Fields=transfer_fields
)

## DODAMO STOLPEC REZULTAT TEHTNICE Z INTEGER DATA TYPE
## STOLPEC TUDI IZRACUNAMO
stolpci_survey_prva_selekcija = [f.name for f in arcpy.ListFields(r"memory\survey_prva_selekcija")]
x = False

for stolpci in stolpci_survey_prva_selekcija:
    if stolpci == "rezultat_tehtnice_int":
        x = True
## Rezultata_tehtnice v survey spremenimo da je int
if x != True:
    arcpy.management.AddField(
        in_table=r"memory\survey_prva_selekcija",
        field_name="rezultat_tehtnice_int",
        field_type="LONG",
        field_precision=None,
        field_scale=None,
        field_length=None,
        field_alias="",
        field_is_nullable="NULLABLE",
        field_is_required="NON_REQUIRED",
        field_domain=""
    )

arcpy.management.CalculateField(
    in_table=r"memory\survey_prva_selekcija",
    field="rezultat_tehtnice_int",
    expression="tehtnica_int(!rezultat_tehtnice!)",
    expression_type="PYTHON3",
    code_block="""def tehtnica_int(rezultat_tehtnice):
    try:
        return int(rezultat_tehtnice)
    except (ValueError, TypeError):
        return None""",
    field_type="LONG",
    enforce_domains="NO_ENFORCE_DOMAINS"
)

## izracunamo pravo vrednost tehtnice
## Od rezultata tehtnice odstejemo tezo kamiona
with arcpy.da.UpdateCursor(r"memory\survey_prva_selekcija", ["registrska_tablica","rezultat_tehtnice_int"]) as cursor:
    for row in cursor:
        registrska_id = row[0]
        rezultat_tehtnice = row[1]
        if registrska_id in slovar_csv and rezultat_tehtnice is not None:
            try:
                csv_vrednost = int(slovar_csv[registrska_id])
                row[1] = rezultat_tehtnice - csv_vrednost
                cursor.updateRow(row)
            except (TypeError, ValueError):
                pass

## Prenesemo atribute tip_odpadka;ekipa;rezultat_tehtnice_int iz sloja survey v linijski sloj, ki je nastal v prejšnjem koraku
join_target = r"memory\gis_gis_device_positions_history_PointsToLine_VS"
join_fields = ["tip_odpadka", "ekipa", "rezultat_tehtnice_int"] # stolpci ki jih bomo prenesli

existing_fields = [f.name for f in arcpy.ListFields(join_target)]
fields_to_delete = [field for field in join_fields if field in existing_fields]

if fields_to_delete:
    arcpy.management.DeleteField(join_target, fields_to_delete) # Ce te stolpci ze obstjaajo jih prej zbrisemo
                                                                # da potem naredimo join
arcpy.management.JoinField(
    in_data=join_target,
    in_field="survey_global_id",
    join_table=r"memory\survey_prva_selekcija",
    join_field="globalid",
    fields=join_fields,
    fm_option="NOT_USE_FM",
    field_mapping=None,
    index_join_fields="NO_INDEXES"
)
print("preneseni so atributi tip_odpadka;ekipa;rezultat_tehtnice_int v sloj memory\gis_gis_device_positions_history_PointsToLine_VS iz surveya")

global_id_v_point2line2 = []

with arcpy.da.SearchCursor(r"memory\gis_gis_device_positions_history_PointsToLine_VS", ["survey_global_id"]) as cursor:
    for row in cursor:
        survey_global_id = row[0]
        global_id_v_point2line2.append(survey_global_id)
stevilo_global_id = len(set(global_id_v_point2line2))
print(f"število globalID iz surveya v linijski sloj je: {stevilo_global_id}")

## Dodamo stolpec stevilo ljudi
x = False
for stolpci in existing_fields:
    if stolpci == "stevilo_ljudi":
        x = True
## Rezultata_tehtnice v survey spremenimo da je int
if x != True:
## Dodamo stolpec stevilo_ljudi na point2line sloj
    arcpy.management.AddField(
        in_table=r"memory\gis_gis_device_positions_history_PointsToLine_VS",
        field_name="stevilo_ljudi",
        field_type="SHORT",
        field_precision=None,
        field_scale=None,
        field_length=None,
        field_alias="",
        field_is_nullable="NULLABLE",
        field_is_required="NON_REQUIRED",
        field_domain=""
    )
print("Dodan stolpec stevilo_ljudi")

##OD TU DALJE RACUNAMO PORABLJENE URE
min_max_cas = {} # ustvarimo prazen slovar v katerega bomo zapisali survey global id 
                 # in mix in max cas za ta global id 

with arcpy.da.SearchCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS", 
    ["survey_global_id", "START_timegps"]
) as cursor:
    for global_id, timegps in cursor:
        if global_id not in min_max_cas:
            # first occurrence
            min_max_cas[global_id] = [timegps, timegps]
        else:
            # update min
            if timegps < min_max_cas[global_id][0]:
                min_max_cas[global_id][0] = timegps
            # update max
            if timegps > min_max_cas[global_id][1]:
                min_max_cas[global_id][1] = timegps
print(f"ustvarjen slovar min_max_cas v katerem je: {len(min_max_cas)} zapisov")

## Izracunamo stevilo dodeljenih ekip
stevilo_ljudi = {}

with arcpy.da.SearchCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    ["survey_global_id", "ekipa"]
) as cursor:
    for row in cursor:
        survey_id = row[0]
        ekipa = row[1]
        if ekipa:
            stevilo_ljudi[survey_id] = len(ekipa.split(",")) + 1 ## stolpec ekipa splitamo po ",", preštejemo število splitrov in dodamo +1 (voznik)

## Zapisemo stevilo ljudi v stolpec stevilo_ljudi
with arcpy.da.UpdateCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS", ["survey_global_id", "stevilo_ljudi"]) as cursor:
    for row in cursor:
        survey_id = row[0]
        if survey_id in stevilo_ljudi:
            row[1] = int(stevilo_ljudi[survey_id])
            cursor.updateRow(row)
print("Izracunano stevilo ljudi")

## IZPISEMO KOLIKO VRSTIC
vse_vrstice = 0
vrstice_z_ekipo = 0
unikatni_ids = set()

with arcpy.da.SearchCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    ["survey_global_id", "ekipa"]
) as cursor:
    for survey_id, ekipa in cursor:
        vse_vrstice += 1
        unikatni_ids.add(survey_id)

        if ekipa:
            vrstice_z_ekipo += 1
            stevilo_ljudi[survey_id] = len(ekipa.split(",")) + 1

print("vse vrstice:", vse_vrstice)
print("unikatni survey_id:", len(unikatni_ids))
print("vrstice z ekipo:", vrstice_z_ekipo)
print("ključi v slovarju:", len(stevilo_ljudi))

## Izpisemo ce kaksen survey id manjka 
manjkajoci_ids = sorted(unikatni_ids - set(stevilo_ljudi.keys()))
print("manjkajoči survey_id:", len(manjkajoci_ids))
for survey_id in manjkajoci_ids:
    print(survey_id)

## DODAMO STOLPEC cas_voznje
x = False
for stolpci in existing_fields:
    if stolpci == "cas_voznje":
        x = True

if x != True:
## Dodamo stolpec čas voznje
    arcpy.management.AddField(
        in_table=r"memory\gis_gis_device_positions_history_PointsToLine_VS",
        field_name="cas_voznje",
        field_type="FLOAT",
        field_precision=None,
        field_scale=None,
        field_length=None,
        field_alias="",
        field_is_nullable="NULLABLE",
        field_is_required="NON_REQUIRED",
        field_domain=""
    )

## V STOLPEC cas_voznje zapisemo cas trajanja voznje
with arcpy.da.UpdateCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    ["survey_global_id", "cas_voznje"]
) as cursor:

    for row in cursor:
        survey_id = row[0]

        if survey_id in min_max_cas:                    # Samo ce je survey_id v slovarju min_max_cas
            min_time, max_time = min_max_cas[survey_id]

            trajanje = max_time - min_time

            # trajanje v minutah (celo število)
            cas_voznje = int(trajanje.total_seconds() // 60)

            row[1] = cas_voznje
            cursor.updateRow(row)
print("Cas voznje zapisan v stopec cas_voznje")

## DODAMO STOLPEC skupni_cas
x = False
for stolpci in existing_fields:
    if stolpci == "skupni_cas":
        x = True
if x != True:
## dodamo stolpec skupni_cas
    arcpy.management.AddField(
        r"memory\gis_gis_device_positions_history_PointsToLine_VS",
        "skupni_cas",
        "SHORT",
        field_length=20
    )
## SKUPNI CAS ZAPISEMO V STOLPEC skupni_cas
with arcpy.da.UpdateCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    ["cas_voznje", "stevilo_ljudi", "skupni_cas"]
) as cursor:

    for row in cursor:
        cas_voznje = row[0]
        st_ljudi = row[1]
        # ce cas voznje ni Null in stevilo ljudi ni Null
        # potem je skupne_minute = cas_voznje * st_ljudi
        if cas_voznje is not None and st_ljudi is not None:
            skupne_minute = cas_voznje * st_ljudi
            # naredimo da je int in zaokrozimo
            skupne_ure = int((skupne_minute / 60) + 0.5)

            row[2] = skupne_ure
            cursor.updateRow(row)
print("Izracunan skupni cas")

x = False
for stolpci in existing_fields:
    if stolpci == "dolzina_voznje":
        x = True
if x != True:
## dodamo stolpec dolzina_voznje

    arcpy.management.AddField(
        in_table=r"memory\gis_gis_device_positions_history_PointsToLine_VS",
        field_name="dolzina_voznje",
        field_type="LONG",
        field_precision=2,
        field_scale=None,
        field_length=None,
        field_alias="",
        field_is_nullable="NULLABLE",
        field_is_required="NON_REQUIRED",
        field_domain=""
    )

seznam_dolzina = {} # Ustvarimo seznam v katerega za vsak survey id zapisemo dolzino voznje

with arcpy.da.SearchCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    ["survey_global_id", "SHAPE@Length"]
) as cursor:

    for survey_id, dolzina in cursor:
        if dolzina is None:
            continue

        # preberi trenutno vrednost za ta survey_id, če pa ključ še ne obstaja, vzemi 0.
        seznam_dolzina[survey_id] = seznam_dolzina.get(survey_id, 0) + dolzina
# Zapisemo dolzino voznje v memory sloj
with arcpy.da.UpdateCursor(
    r"memory\gis_gis_device_positions_history_PointsToLine_VS",
    ["survey_global_id", "dolzina_voznje"]
) as cursor:

    for row in cursor:
        survey_id = row[0]

        if survey_id in seznam_dolzina:
            row[1] = seznam_dolzina[survey_id]
            cursor.updateRow(row)

## Preimenujemo field names in dodamo aliase
in_fc = r"memory\gis_gis_device_positions_history_PointsToLine_VS"
out_fc = r"memory\gps_data_point2line"

field_specs = [
    ("survey_global_id", "survey_global_id", "survey_global_id"),
    ("datum", "Datum", "START_run_date"),
    ("id_registrske", "Registrska številka", "START_id_registrske"),
    ("vozilo_tip", "Tip vozila", "START_vozilo_tip"),
    ("START_distance", "START_distance", "START_distance"),
    ("START_device_id", "START_device_id", "START_device_id"),
    ("timegps", "timegps", "START_timegps"),
    ("tip_odpadka", "Tip odpadka", "tip_odpadka"),
    ("ekipa", "Ekipa", "ekipa"),
    ("rezultat_tehtnice_int", "Rezultat tehtnice", "rezultat_tehtnice_int"),
    ("stevilo_ljudi", "Število ljudi", "stevilo_ljudi"),
    ("cas_voznje", "Čas vožnje", "cas_voznje"),
    ("skupni_cas", "Skupni čas vožnje (h)", "skupni_cas"),
    ("dolzina_voznje", "Dolžina vožnje (m)", "dolzina_voznje"),
]

field_mappings = arcpy.FieldMappings()

for out_name, out_alias, in_name in field_specs:
    fmap = arcpy.FieldMap()
    fmap.addInputField(in_fc, in_name)

    out_field = fmap.outputField
    out_field.name = out_name
    out_field.aliasName = out_alias
    fmap.outputField = out_field

    field_mappings.addFieldMap(fmap)

arcpy.conversion.ExportFeatures(
    in_features=in_fc,
    out_features=out_fc,
    where_clause="",
    use_field_alias_as_name="NOT_USE_ALIAS",
    field_mapping=field_mappings,
    sort_field=None
)

arcpy.management.Dissolve(
    in_features=r"memory\gps_data_point2line",
    out_feature_class="gps_data_point2line_diss",
    dissolve_field="survey_global_id;datum;id_registrske;vozilo_tip;START_distance;START_device_id;tip_odpadka;ekipa;rezultat_tehtnice_int;stevilo_ljudi;cas_voznje;skupni_cas;dolzina_voznje",
    statistics_fields=None,
    multi_part="MULTI_PART",
    unsplit_lines="UNSPLIT_LINES",
    concatenation_separator=""
)

## PRENESEMO "start_time_2plus", "end_time_2plus", "Dan_v_tednu" V "gps_data_point2line_diss"
join_target = "gps_data_point2line_diss"
join_fields = ["start_time_2plus", "end_time_2plus", "Dan_v_tednu"]

existing_fields = [field.name for field in arcpy.ListFields(join_target)]
fields_to_delete = [field_name for field_name in join_fields if field_name in existing_fields]

if fields_to_delete:
    arcpy.management.DeleteField(join_target, fields_to_delete)

arcpy.management.JoinField(
    in_data=join_target,
    in_field="survey_global_id",
    join_table=r"memory\survey_prva_selekcija",
    join_field="globalid",
    fields=join_fields,
    fm_option="NOT_USE_FM",
    field_mapping=None,
    index_join_fields="NO_INDEXES"
)

in_table = "gps_data_point2line_diss"
out_table = "gps_data_point2line_diss_tabela"

field_specs = [
    ("survey_global_id", "survey_global_id", "survey_global_id"),
    ("id_registrske", "Registrska številka", "id_registrske"),
    ("tip_odpadka", "Tip odpadka", "tip_odpadka"),
    ("rezultat_tehtnice_int", "Rezultat tehtnice", "rezultat_tehtnice_int"),
    ("stevilo_ljudi", "Število ljudi", "stevilo_ljudi"),
    ("cas_voznje", "Čas vožnje", "cas_voznje"),
    ("skupni_cas", "Skupni čas vožnje (h)", "skupni_cas"),
    ("dolzina_voznje", "Dolžina vožnje (m)", "dolzina_voznje"),
    ("start_time_2plus", "Začetek vožnje", "start_time_2plus"),
    ("end_time_2plus", "Konec vožnje", "end_time_2plus"),
    ("Dan_v_tednu", "Dan v tednu", "Dan_v_tednu")
]

field_mappings = arcpy.FieldMappings()

for out_name, out_alias, in_name in field_specs:
    fmap = arcpy.FieldMap()
    fmap.addInputField(in_table, in_name)

    out_field = fmap.outputField
    out_field.name = out_name
    out_field.aliasName = out_alias
    fmap.outputField = out_field

    field_mappings.addFieldMap(fmap)

arcpy.conversion.ExportTable(
    in_table=in_table,
    out_table=out_table,
    where_clause="",
    use_field_alias_as_name="NOT_USE_ALIAS",
    field_mapping=field_mappings,
    sort_field=None
)

## iZBRISEMO STOLPCE, KI JIH NE POTREBUJEMO V "gps_data_point2line_diss"
arcpy.management.DeleteField("gps_data_point2line_diss",
                             ['START_distance',
 'START_device_id',
 'tip_odpadka',
 'ekipa',
 'rezultat_tehtnice_int',
 'stevilo_ljudi',
 'cas_voznje',
 'skupni_cas',
 'dolzina_voznje'])

# NAREDIMO RELATIONSHIP CLASS
arcpy.management.CreateRelationshipClass(
    origin_table="gps_data_point2line_diss",
    destination_table="gps_data_point2line_diss_tabela",
    out_relationship_class="relacija",
    relationship_type="SIMPLE",
    forward_label="trase",
    backward_label="relacijska tabela",
    message_direction="NONE",
    cardinality="ONE_TO_MANY",
    attributed="NONE",
    origin_primary_key="id_registrske",
    origin_foreign_key="id_registrske",
    destination_primary_key="",
    destination_foreign_key=""
)