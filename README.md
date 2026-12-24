# Freeniture — furniture design for FreeCAD

**[English](#english) · [Türkçe](#türkçe)**

Freeniture is a free, open-source FreeCAD workbench for designing board furniture step by step — from a single
bookcase to a full kitchen. You fill in a guided form and get a real, parametric FreeCAD model, plus what the workshop
needs: cut list, sheet plan, hardware list, costs, scaled technical drawings, drilling plans and CNC files.

| Guided panel | Technical drawing | Sheet plan |
|---|---|---|
| ![The Freeniture panel](docs/guide/en/05_added.png) | ![A technical drawing](docs/guide/en/13_drawing_pdf.png) | ![A sheet plan](docs/guide/en/09_sheet_plan.png) |

---

## English

### What it does

- **Cabinets from templates**: kitchen base, drawer, combo and wall units, corner units, bookcases, wardrobes
  (also with sliding doors), nightstands, chests of drawers, TV units — and desks, tables, benches and beds made of
  boards. Every size, shelf, partition, door, drawer, base, joint and material is set in numbered steps.
- **Click a part to change it**: one shelf one hole up, one door hinged on the other side, one board in another
  material — the rest keeps following the rules.
- **Kitchens**: walls with windows and doors, runs along the walls, appliances and their cabinets, worktops with
  sink and hob cut-outs, islands, and checks against service points and clearances.
- **Workshop outputs**: cut list and edge banding (CSV), sheet plan, hardware list with real Blum, Hettich, Grass
  and Samet systems, labour and quote, labels with barcodes, technical drawings (PDF and FreeCAD TechDraw), drilling
  plans, DXF and G-code, STEP.
- **32 mm system**: Minifix, dowels, Confirmat, shelf pins, hinge cups and runner holes drilled as the hardware
  makers' catalogues give them, on both boards of every joint.
- **English and Turkish**, millimetres or inches, a built-in guide, lessons and picture tips.

The full list is in **[docs/FEATURES.md](docs/FEATURES.md)**. **Formniture**, a door designer (arches, pockets,
V grooves, glass openings), comes with it as a second workbench.

### Requirements

- **FreeCAD 1.0 or newer.** Nothing else: no other workbench and no extra Python packages.
- Developed and tested mostly on **Windows** with FreeCAD 1.1. An install script for Linux and macOS is included, but
  those systems have been tested much less — reports are very welcome.

### Install

**From inside FreeCAD (recommended):**

1. Open **Tools → Addon Manager** (the first time its list can take about a minute). If **Freeniture** is in the list, choose it, press **Install**, restart FreeCAD and
   go to step 4.
2. If it is not in the list, add this repository once: in the Addon Manager's settings (the gear, or **Edit →
   Preferences → Addon Manager**), under **Custom repositories** press **+** and enter
   `https://github.com/mustafakrkmz/Freeniture-for-FreeCAD` with the branch `main`.
3. Open the Addon Manager again, search for *freeniture*, choose **Freeniture-for-FreeCAD** (an added repository is listed by
   its own name), press **Install** and restart FreeCAD.
4. Pick **Freeniture** in the workbench list. Updates come through the Addon Manager too.

**By hand** (without the Addon Manager, or to work on the code) — not together with the way above:

1. Install [FreeCAD](https://www.freecad.org), start it once and close it.
2. Download Freeniture: on this page **Code → Download ZIP**, then unzip it into a folder you keep (for example
   `Documents\Freeniture`). FreeCAD runs Freeniture from that folder, so do not delete or move it afterwards.
   With git: `git clone https://github.com/mustafakrkmz/Freeniture-for-FreeCAD.git`.
3. On Windows double-click **`Install.cmd`** in that folder (if Windows warns about an unknown publisher:
   *More info → Run anyway*). On Linux or macOS run `python3 tools/install.py` in that folder.
   It asks first (type **y**, then Enter), then links the folder into the `Mod` folder of your FreeCAD
   (`--mod-dir` names another folder).
4. Restart FreeCAD and pick **Freeniture** in the workbench list.

To update, download the ZIP again and unzip it over the same folder (with git: `git pull`), then restart FreeCAD.
To remove, run the same command with `--uninstall`: it removes only the link; the folder and your data stay.

### Your first cabinet

1. Choose **Freeniture** in the workbench list and press **New project**.
2. In **1. Cabinet type and name** pick a template; the form fills at once.
3. Change sizes, shelves, doors and drawers in the numbered steps (− / +, or type and press Enter).
4. Press **＋ Add cabinet**. The next cabinet lines up next to it.
5. Open **Drawings and lists** for the drawing, cut list, sheet plan, holes, hardware and cost.

Freeniture leaves FreeCAD's own panels and toolbars as you have them; its panel is a tab beside the **Model** tree.

The illustrated **[start guide](docs/GUIDE.md)** goes through it with pictures; inside FreeCAD, **Guide** on the
Freeniture toolbar opens it, and **Lessons…** teaches it step by step.

### Before you send anything to production

Freeniture is young (version 0.6). Check its results like you would check a new colleague's:

- **Hardware and drilling values** follow the common 32 mm system and the makers' catalogues; check them against
  the catalogue of the hardware you actually buy.
- **CNC files**: DXF and G-code are standard formats; run a new program dry or in a simulator first. The **woodWOP
  MPR** output for Homag machines is **experimental** and marked so in every file — do not use it for production
  before it has been tried on your machine.
- **Prices** are empty until you enter yours (Cost tab); they stay on your computer.
- **Experimental and hidden by default**: *bound parts* (boards placed by the faces around them). ⚙ › **Hidden
  menus** shows them; they are not meant for production yet.

### Privacy and network

Freeniture sends nothing about you or your projects anywhere and has no telemetry. It connects to the internet only
for this:

- **Decor photos**: the first render that uses a decor colour asks whether its photo may be downloaded from the board
  maker's or its dealer's website; only after a yes is it downloaded and kept on your computer for the render. Change
  your answer in ⚙ › **Materials and edge bands** › *Decor photos*.

The optional **assistant connection** (⚙ › **Assistant connection**) lets an AI assistant on your computer, such as
Claude Desktop, read and build your project. It is **off** until you turn it on, listens only on this computer
(127.0.0.1) and needs a secret key. Turning it on first says what a connected assistant can do and asks you; the panel
says so again at every start.

### Problems and ideas

Please open an issue: **[GitHub Issues](https://github.com/mustafakrkmz/Freeniture-for-FreeCAD/issues)**. Inside
FreeCAD, **Report a problem** (Freeniture menu › Help) copies the versions and the last lines of the log for you to paste.

### More

- [Features in detail](docs/FEATURES.md) · [Start guide](docs/GUIDE.md) · [Commands and scripting](docs/API.md)
- [Architecture](ARCHITECTURE.md) · [Contributing and translating](CONTRIBUTING.md)

### Licence

Free and open source: Copyright (C) 2026 Mustafa Korkmaz, licensed under **GPL-3.0-or-later**
([LICENSE](LICENSE)), with additional terms on the name "Freeniture" ([NOTICE.md](NOTICE.md)). Anyone may use it
freely, in paid work too; whoever passes it on must pass on its source code, and changed versions need another name.

Drilling conventions were cross-checked against the
[Woodworking workbench](https://github.com/dprojects/Woodworking) by Darek L (MIT), which
Freeniture does not need at run time.

---

## Türkçe

Freeniture, levha mobilyayı adım adım tasarlamak için ücretsiz ve açık kaynaklı bir FreeCAD tezgâhıdır: tek bir
kitaplıktan bütün bir mutfağa kadar. Yönlendirmeli bir formu doldurursunuz; gerçek, parametrik bir FreeCAD modeli ve
atölyenin ihtiyacı olanlar gelir: kesim listesi, levha planı, aksesuar listesi, maliyet, ölçekli teknik çizim, delik
planı ve CNC dosyaları.

| Yönlendirmeli panel | Teknik çizim | Levha planı |
|---|---|---|
| ![Freeniture paneli](docs/guide/05_added.png) | ![Teknik çizim](docs/guide/13_drawing_pdf.png) | ![Levha planı](docs/guide/09_sheet_plan.png) |

### Neler yapar

- **Şablondan dolap**: mutfak alt, çekmeceli, kapak+çekmece ve üst dolaplar, köşe dolapları, kitaplıklar, gardıroplar
  (sürgü kapaklı da), komodinler, şifonyerler, TV üniteleri — ve levhadan çalışma masası, masa, bank ve yatak. Her
  ölçü, raf, ara dikme, kapak, çekmece, baza, bağlantı ve malzeme numaralı adımlarda seçilir.
- **Değiştirmek için parçaya tıklayın**: bir rafı bir delik yukarı, bir kapağı öbür yana menteşeli, bir levhayı başka
  malzemeden yapın — gerisi kurallara uymaya devam eder.
- **Mutfak**: pencereli ve kapılı duvarlar, duvar boyunca dolap sıraları, cihazlar ve dolapları, eviye ve ocak
  kesikli tezgâh, ada, tesisat noktaları ve mesafe kontrolleri.
- **Atölye çıktıları**: kesim listesi ve bantlama (CSV), levha planı, gerçek Blum, Hettich, Grass ve Samet
  sistemleriyle aksesuar listesi, işçilik ve teklif, barkodlu etiketler, teknik çizim (PDF ve FreeCAD TechDraw),
  delik planı, DXF ve G-kodu, STEP.
- **32 mm sistemi**: Minifix, kavela, konfirmat, raf pimi, menteşe kapları ve ray delikleri, üreticilerin
  kataloglarındaki gibi, her birleşimin iki levhasına da delinir.
- **Türkçe ve İngilizce**, milimetre ya da inç, yerleşik kılavuz, dersler ve resimli ipuçları.

Tam liste **[docs/OZELLIKLER.md](docs/OZELLIKLER.md)** dosyasında. Kapak tasarımcısı **Formniture** (kemer, göbek,
V hat, cam yeri) ikinci bir tezgâh olarak birlikte gelir.

### Gereksinimler

- **FreeCAD 1.0 veya yenisi.** Başka bir şey gerekmez: başka tezgâh da ek Python paketi de yok.
- Çoğunlukla **Windows**'ta, FreeCAD 1.1 ile geliştirilip test edildi. Linux ve macOS için kurulum betiği var, ama bu
  sistemlerde çok daha az denendi — geri bildirimleriniz çok değerli.

### Kurulum

**FreeCAD'in içinden (önerilen):**

1. **Araçlar → Addon Manager**'ı (Eklenti yöneticisi) açın; bu pencere FreeCAD 1.1'de Türkçeye çevrilmemiştir ve liste
   ilk seferde bir dakika kadar sürebilir. **Freeniture** listedeyse seçip **Install**'a basın, FreeCAD'i yeniden
   başlatın ve 4. adıma geçin.
2. Listede yoksa bu depoyu bir kez ekleyin: Eklenti yöneticisinin ayarlarında (**Düzenle → Tercihler → Addon
   Manager**) **Custom repositories** bölümünde **+**'ya basıp
   `https://github.com/mustafakrkmz/Freeniture-for-FreeCAD` adresini ve dal olarak `main` yazın.
3. Eklenti yöneticisini yeniden açın, *freeniture* yazıp aratın, **Freeniture-for-FreeCAD**'i seçin (eklenen depo kendi
   adıyla listelenir), **Install**'a basın ve FreeCAD'i yeniden başlatın.
4. Tezgâh listesinden **Freeniture**'ı seçin. Güncellemeler de Eklenti yöneticisinden gelir.

**Elle** (Eklenti yöneticisi olmadan ya da kod üzerinde çalışmak için) — yukarıdaki yolla birlikte kullanmayın:

1. [FreeCAD](https://www.freecad.org)'i kurun, bir kez açıp kapatın.
2. Freeniture'ı indirin: bu sayfada **Code → Download ZIP**, sonra ZIP'i saklayacağınız bir klasöre açın (örneğin
   `Belgeler\Freeniture`). FreeCAD Freeniture'ı o klasörden çalıştırır; sonradan silmeyin, taşımayın.
   git ile: `git clone https://github.com/mustafakrkmz/Freeniture-for-FreeCAD.git`.
3. Windows'ta o klasördeki **`Install.cmd`** dosyasına çift tıklayın (Windows "bilinmeyen yayıncı" derse: *Ek bilgi →
   Yine de çalıştır*). Linux ve macOS'ta o klasörde `python3 tools/install.py` çalıştırın. Önce sorar (**e** yazıp
   Enter), sonra klasörü FreeCAD'inizin `Mod` klasörüne bağlar (`--mod-dir` başka bir klasör verir).
4. FreeCAD'i yeniden başlatın, tezgâh listesinden **Freeniture**'ı seçin.

Güncellemek için ZIP'i yeniden indirip aynı klasörün üzerine açın (git ile: `git pull`), FreeCAD'i yeniden başlatın.
Kaldırmak için aynı komutu `--uninstall` ile çalıştırın: yalnız bağlantı silinir, klasör ve verileriniz kalır.

### İlk dolabınız

1. Tezgâh listesinden **Freeniture**'ı seçin, **Yeni proje**'ye basın.
2. **1. Dolap tipi ve adı** adımında bir şablon seçin; form hemen dolar.
3. Ölçüleri, rafları, kapakları ve çekmeceleri numaralı adımlarda değiştirin (− / + ya da yazıp Enter).
4. **＋ Dolabı ekle**'ye basın. Sonraki dolap yanına dizilir.
5. Çizim, kesim listesi, levha planı, delikler, aksesuar ve maliyet için **Çizimler ve listeler**'i açın.

Freeniture, FreeCAD'in kendi panellerine ve araç çubuklarına dokunmaz; paneli **Model** ağacının yanında bir sekmedir.

Resimli **[başlangıç kılavuzu](docs/KILAVUZ.md)** bunu adım adım gösterir; FreeCAD içinde Freeniture araç
çubuğundaki **Kılavuz** onu açar, **Dersler…** de adım adım öğretir.

### Üretime göndermeden önce

Freeniture genç bir program (sürüm 0.6). Sonuçlarını yeni bir çalışma arkadaşınınkini kontrol eder gibi kontrol edin:

- **Aksesuar ve delik ölçüleri** yaygın 32 mm sistemine ve üreticilerin kataloglarına göredir; gerçekten aldığınız
  aksesuarın kataloğuyla doğrulayın.
- **CNC dosyaları**: DXF ve G-kodu standart biçimlerdir; yeni bir programı önce boşta ya da bir simülatörde
  çalıştırın. Homag makineleri için **woodWOP MPR** çıktısı **deneyseldir** ve her dosyada öyle işaretlidir —
  makinenizde denenmeden üretimde kullanmayın.
- **Fiyatlar** siz girene kadar boştur (Maliyet sekmesi); yalnız bu bilgisayarda saklanır.
- **Deneysel ve varsayılan olarak gizli**: *bağlı parçalar* (çevresindeki yüzlere göre yerleşen levhalar).
  ⚙ › **Gizli menüler** onları gösterir; şimdilik üretim için değildir.

### Gizlilik ve ağ

Freeniture sizinle ya da projelerinizle ilgili hiçbir şeyi hiçbir yere göndermez, kullanım verisi toplamaz. İnternete
yalnız şunun için bağlanır:

- **Desen fotoğrafları**: desen rengi kullanan ilk render, fotoğrafın levha üreticisinin ya da bayisinin sitesinden
  indirilip indirilmeyeceğini sorar; yalnız "evet" derseniz indirilir ve render için bu bilgisayarda saklanır. Cevabınızı
  ⚙ › **Malzemeler ve kenar bantları** › *Desen fotoğrafları*'ndan değiştirebilirsiniz.

İsteğe bağlı **ajan bağlantısı** (⚙ › **Ajan bağlantısı**), bilgisayarınızdaki bir yapay zekâ asistanının (ör. Claude
Desktop) projenizi okuyup kurmasını sağlar. Siz açana kadar **kapalıdır**, yalnız bu bilgisayarda (127.0.0.1) dinler
ve gizli bir anahtar ister. Açarken bağlanan asistanın neler yapabileceğini söyler ve onayınızı ister; panel bunu her
açılışta yeniden söyler.

### Sorunlar ve öneriler

Lütfen bir kayıt açın: **[GitHub Issues](https://github.com/mustafakrkmz/Freeniture-for-FreeCAD/issues)**. FreeCAD
içinde **Sorun bildir** (Freeniture menüsü › Yardım), yapıştırmanız için sürümleri ve günlüğün son satırlarını kopyalar.

### Daha fazlası

- [Ayrıntılı özellikler](docs/OZELLIKLER.md) · [Başlangıç kılavuzu](docs/KILAVUZ.md) · [Komutlar ve betikler](docs/API.md)
- [Mimari](ARCHITECTURE.md) · [Katkı ve çeviri](CONTRIBUTING.md)

### Lisans

Ücretsiz ve açık kaynak: Telif hakkı (C) 2026 Mustafa Korkmaz, lisans **GPL-3.0-or-later** ([LICENSE](LICENSE)),
"Freeniture" adıyla ilgili ek koşullar [NOTICE.md](NOTICE.md) dosyasında. Herkes ücretli işte de rahatça kullanabilir;
başkasına veren kaynak kodunu da vermek zorundadır, değiştirilmiş sürümler başka bir ad taşır.
