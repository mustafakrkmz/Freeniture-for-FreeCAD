# Ajan tarifi: siparişten üretim dosyalarına

Bu sayfa bir yapay zekâ ajanının (küçük bir model de olur) bir mobilya siparişini Mobilya'nın bütün çıktılarına
çevirmesi içindir. Depoyu okumana gerek yok: yalnız bu sayfa, [agent_cheatsheet.json](agent_cheatsheet.json)
(alanlar, birimler, seçenekler, hazır dolaplar) ve [agent_job_template.json](agent_job_template.json) (iş dosyası
kalıbı) yeter. Çalışmış bir örnek: [agent_example_tv_unit.json](agent_example_tv_unit.json).

## Kurallar

**Yapabilirsin:** kalıbı kopyalayıp doldurmak; yalnız kalıptaki ve kopya kâğıdındaki komutları ve alanları
kullanmak; aşağıdaki tek komutu önce `--dry-run` ile, sonra gerçek çalıştırmak; `report.json`'ı okuyup reddedilen
adımı düzeltmek.

**Yapamazsın:**
- Python kodu yazmak ya da çalıştırmak, depodaki bir dosyayı değiştirmek. Her şey iş dosyasındaki komutlarla olur.
- Denetim (`--dry-run`) `"ok": true` ve `"not_checked": 0` vermeden gerçek çalıştırmak.
- Siparişte olmayan bir ölçüyü uydurmak. Bilinmeyen alanı **yazma** (hazır dolaptan ya da varsayılandan gelir);
  ölçü eksikse sipariş sahibine sor.
- Bir uyarıyı (`warnings`) kendi kafana göre "düzeltmek". Uyarı reddedilme değildir: dosyalar yine çıkar. Uyarıyı
  olduğu gibi sipariş sahibine bildir (örnek: "Kapak genişliği 897 mm; 600 mm üstü kapaklar sarkar").
- `"overwrite": true` kullanmak (sahibi istemedikçe). Var olan bir dosyanın üzerine yazılmaz; yeni ad ver.
- `mpr` (Homag, deneysel) ya da teklif (`export_quote_pdf`) eklemek, istenmedikçe.

## 1. Sipariş formu (atölye sahibi doldurur)

```text
Sipariş kodu: S42            (A-Z, 0-9, en çok 8; parça kimliklerinin başı: S42-D1-01)
İş adı:       Ahmet Bey TV ünitesi
Dolap 1:      tv_unit        (hazır dolap; liste: cabinet_presets)
  Ölçü G×Y×D: 1800 × 450 × 500 mm   (Y baza dahil toplam yükseklik)
  Kapak:      2, çerçeveli, gönye birleşim, profil 60, kapak boşluğu 3
  Raf:        dolabın kendi rafı 0; bağlı raf 1 (pimli)
  Çekmece:    yok            Ara dikme: yok      Baza: 60
  Malzeme:    gövde Suntalam, kapak Suntalam, arkalık MDF
  Kulp:       çubuk, 128     Menteşe: sol, 110°
Dolap 2:      ...            (dolap sırası: yan yana, soldan sağa)
Çıktılar:     hepsi          (CNC biçimleri: dxf, sheet)
```

## 2. Formdan iş dosyasına

[agent_job_template.json](agent_job_template.json)'ı kopyala (`S42.json`), sonra:

1. `SIPKOD` yazan her yere sipariş kodunu, `SIPARIS_ADI` yerine iş adını yaz.
2. Her dolap için bir `cabinet_create` adımı: `preset` = hazır dolap, `spec` = formdaki değerler. Formda olmayan
   alanı `spec`'ten **sil**. Dolapların iç adları sırayla `Cabinet`, `Cabinet001`, `Cabinet002`…
3. Bağlı raf yoksa `bound_create` adımını sil; varsa `object` o dolabın iç adı, `layout.count` raf sayısıdır.
4. `cabinet_explode` adımını her dolap için (`name` = iç adı) tekrarla ya da sil; silersen `export_exploded_pdf`
   dolapları varsayılan açılımla çizer.
5. Dışa aktarma adımlarına dokunma; CNC biçimini formdan al.

| Formda | `spec` alanı |
|---|---|
| Ölçü G×Y×D | `width`, `height`, `depth` (mm) |
| Kapak sayısı (her bölmede) | `door_count` |
| Düz / çerçeveli kapak | `door_style`: `slab` / `framed` |
| Çerçeve birleşimi düz / gönye | `frame_joint`: `butt` / `mitre`; profil eni `frame_width` |
| Kapak boşluğu | `front_gap` |
| Kapak bindirmesi tam / yarım / gömme | `door_overlay`: `full` / `half` / `inset` |
| Kapak ve klapa malzemesi | `front_material`; gövde `material`; arkalık `back_material` |
| Raf (dolabın kendi) | `shelf_count`; raf bağlantısı `shelf_support`: `pins` (pim) / `rafix` (Rafix) / `hidden` (gizli taşıyıcı) / `fixed` (sabit) |
| Çekmece | `drawer_count`, `drawer_height` (0 = eşit), `drawer_position` |
| Ara dikme | `partition_count`, bölme genişlikleri `bay_widths` |
| Baza / ayak | `plinth_height`, `base_type`: `plinth` / `legs` / `plinth_legs`, `leg_model`, `leg_colour`, `plinth_back`, `plinth_supports` |
| Kulp | `handle_type`: `bar` / `knob` / `profile` / `push` / `gola`; `handle_spacing`; model `handle_model` (`rail`, `bow`, `square`, `flat`, `slim`, `cup`, `wood_bar`; düğme `round`, `square_knob`, `mushroom`, `t_knob`, `ring`, `wood_knob`), renk `handle_finish` |
| Çekmece kulbu | `drawer_handles`: `same` (kapaklarla aynı) / `own` (kendi): `drawer_handle_model`, `drawer_handle_spacing`, `drawer_handle_position`, `drawer_handle_finish` |
| Menteşe | `hinge_side`, `hinge_angle` (95 / 110 / 165) |
| Tezgâh | `worktop_thickness` (0 = yok), `worktop_material` |
| Gövde bağlantısı | `connector`: `minifix` / `confirmat` / `dowel` / `pocket` |

Masif mobilya (masa, sehpa, bank, sandalye): `cabinet_create` yerine
`{"command": "solid_create", "args": {"preset": "dining_table_4", "spec": {"length": 1400, "width": 800}}}`;
çıktıları `export_cutlist_csv`, `export_solid_drawing_pdf`, `export_stock_csv`, `export_board_plan_pdf`.

## 3. Çalıştır

Depo klasöründe (`tools\` burada), PowerShell'de. Çıktılar `MOBILYA_OUTPUT_DIR` klasörüne gider; **kısa bir yol**
seç (Windows 260 harf sınırı: CNC dosya adları uzundur).

```powershell
$env:MOBILYA_OUTPUT_DIR = "C:\Siparis\S42"
$fc = "C:\Program Files\FreeCAD 1.0\bin\freecadcmd.exe"
& $fc tools\mobilya_headless.py --pass S42.json -- --dry-run --out C:\Siparis\S42\denetim.json
& $fc tools\mobilya_headless.py --pass S42.json -- --out C:\Siparis\S42\rapor.json
```

`--` şarttır: FreeCAD 1.0 `--pass`'tan sonra yalnız bir değer bırakır, gerisini `--`'den sonra yaz. Çıkış kodu 0
= her adım tamam. Ekrana yazılanı değil, `--out` dosyasını oku (ekranda FreeCAD'in ilerleme satırları da vardır).
`freecadcmd` ayrı bir süreçtir: açık FreeCAD pencerelerine ve belgelerine dokunmaz. Denetim adımları gizli, atılacak
bir kopyada kurar; dosya yazmaz. Tek dolap: denetim ~8 s, gerçek çalıştırma ~3 s.

## 4. report.json'ı oku, düzelt

```json
{"ok": false, "steps": 15, "results": [
  {"step": 2, "command": "cabinet_create", "ok": false, "code": "invalid_arguments",
   "error": "Invalid arguments for cabinet_create: ..."}]}
```

İlk `"ok": false` olan adımı bul (iş orada durur), `code`'a göre düzelt, yeniden **denetle**:

| `code` | Ne yap |
|---|---|
| `invalid_arguments` | Alan adı, tipi ya da aralığı yanlış: kopya kâğıdındaki adla ve seçeneklerle yaz. |
| `refused` | Kural izin vermiyor; `error` nedenini Türkçe söyler (sığmayan raf, olmayan yüz…). O değeri düzelt; ölçüyse sahibine sor. |
| `not_found` | İç ad yanlış (`Cabinet001`…): `cabinet_create` sonucundaki `"name"`'e bak. |
| `exists` | Dosya ya da CNC klasörü var: yeni ad ver (ya da sahibi isterse `overwrite`). |
| `empty` | Aktarılacak bir şey yok (ör. dolapsız projede kesim listesi). |
| `no_freecad` | `python` ile değil `freecadcmd` ile çalıştır. |
| `failed` | Dosya yazılamadı: klasör yolu kısa ve yazılabilir mi? |

Her başarılı adımın `result`'ında `warnings` olabilir; `checks_run` hepsini toplar. Bunları sipariş sahibine
listele. Sonunda sahibine: çıktı klasörü, dosyalar, uyarılar.

## 5. Hangi çıktı neyi ister

| Çıktı | Komut | FreeCAD gerekir mi |
|---|---|---|
| Kesim listesi (CSV) | `export_cutlist_csv` | evet, `freecadcmd` (pencere yok) |
| Bant listesi (CSV) | `export_banding_csv` | evet, `freecadcmd` |
| Delik planı (PDF), delik listesi (CSV) | `export_drilling_pdf`, `export_hole_csv` | evet, `freecadcmd` |
| Etiketler (PDF) | `export_labels_pdf` | evet, `freecadcmd` |
| Dolap çizimleri (PDF) | `export_drawing_pdf` | evet, `freecadcmd` |
| CNC klasörü (DXF, plaka programları, README) | `export_cnc` | evet, `freecadcmd` |
| Üretim raporu (PDF), proje verisi (JSON), proje (.FCStd) | `export_report_pdf`, `export_json`, `project_save` | evet, `freecadcmd` |
| Patlatılmış görünüm ayarı ve PDF'i (her dolaba bir sayfa, numaralı parçalar, montaj sırası) | `cabinet_explode`, sonra `export_exploded_pdf` | evet, `freecadcmd` |
| Katalog, hazır dolaplar, tek adımın önizlemesi (parçalar ve ölçüleri) | `--catalogue`, `templates_list`, `dry_run` | **hayır**: `python -m mobilya.api --batch S42.json --dry-run` (belge isteyen adımlar `"skipped"` olur) |

PDF'ler `freecadcmd`'de FreeCAD'in kendi Qt'siyle pencere açmadan çizilir. Etiket tasarımı, makine profili,
fiyatlar atölyenin FreeCAD'de kaydettiği ayarlardan gelir.
