# Freeniture Başlangıç Kılavuzu

Hoş geldiniz, ustam. Bu kılavuz Freeniture eklentisini adım adım anlatır.
Bilgisayar bilgisi gerekmez. Her adımda tek bir iş yaparsınız.
Önemli adımların yanında ekranın resmi var. Ekranda gördüğünüz yazılar burada **kalın** yazılmıştır.

> İpucu: Takıldığınız yerde panelin altındaki sarı kutuya bakın.
> Bir alana tıkladığınızda, o alanın ne işe yaradığı orada yazar.
> Yeni mi başladınız? Araç çubuğundaki **Dersler** düğmesi sizi FreeCAD'in içinde adım adım götürür.

*English: [GUIDE.md](GUIDE.md)*

## İçindekiler

1. [Kurulum](#1-kurulum)
2. [Ekranı tanıyalım](#2-ekranı-tanıyalım)
3. [İlk dolabım](#3-ilk-dolabım)
4. [Bir mutfak](#4-bir-mutfak)
5. [Masa ve sandalye](#5-masa-ve-sandalye)
6. [Atölyeye gönderme](#6-atölyeye-gönderme)
7. [Ayarlar ve ajan bağlantısı](#7-ayarlar-ve-ajan-bağlantısı)
8. [Sık karşılaşılan sorunlar](#8-sık-karşılaşılan-sorunlar)
9. [Kısayollar ve ipuçları](#9-kısayollar-ve-ipuçları)

---

## 1. Kurulum

Freeniture, FreeCAD adlı ücretsiz çizim programının içinde çalışır. Önce FreeCAD'i kurarız.

1. [freecad.org](https://www.freecad.org) adresinden **FreeCAD 1.0** veya daha yenisini indirip kurun.
2. Freeniture klasörünü açın.
3. **`Install.cmd`** dosyasına çift tıklayın.
4. Siyah bir pencere açılır ve bir soru sorar. **e** yazın ve **Enter**'a basın.
5. "Kuruldu" yazısını görünce herhangi bir tuşa basın. Pencere kapanır.
6. FreeCAD açıksa kapatın. Sonra FreeCAD'i yeniden açın.
7. Üstteki araç çubuğunda çalışma ortamı (workbench) listesini açın ve **Freeniture**'ı seçin.

Freeniture paneli ekranın solunda açılır. Kurulum bu kadar.

Atölyenizin verileri (fiyatlar, malzemeler, stok, şablonlar, ayarlar) `%APPDATA%\FreeCAD\Freeniture` klasöründe durur;
eski `Mobilya` klasörü varsa ilk açılışta oraya kopyalanır. Kaydettiğiniz çıktılar `Belgeler\Freeniture` klasörüne
gider.

> İpucu: Windows "bilinmeyen yayıncı" diye uyarabilir. Dosyayı güvendiğiniz bir yerden aldıysanız
> **Ek bilgi** ve **Yine de çalıştır**'a basın.

> İpucu: "FreeCAD bulunamadı" yazarsa FreeCAD kurulu değildir ya da başka bir yere kurulmuştur.
> Önce 1. adımı yapın.

Linux ve macOS'ta `Install.cmd` yerine `python tools/install.py` komutunu çalıştırın.
Kaldırmak için aynı komutun sonuna `--uninstall` ekleyin. Bu yalnız bağlantıyı siler, dosyalarınıza dokunmaz.

---

## 2. Ekranı tanıyalım

Ekranda üç şey var: soldaki **panel**, **Çizimler ve listeler** sekmesi ve **3B görünüm**.

### Soldaki panel

![Freeniture paneli ilk açıldığında](guide/01_panel_start.png)

Panel sade ve az yer kaplar. **Yeni proje**, **Aç** ve **Kaydet** panelde değil, Freeniture araç çubuğunun en
başındadır; **⚙ Ayarlar ve yönetim…** **Freeniture · Yardım** araç çubuğunda ve **Freeniture ▸ Ayarlar** menüsünün
başındadır (aşağıda "Menüler, araç çubukları ve Komut bul" ve "Ayarlar ve ajan bağlantısı"). Panelde yukarıdan
aşağıya:

- **Proje:** satırı: açık projenin adı ve kayıtlı olup olmadığı.
- **Malzeme yönetimi** (proje satırının sağında): ürünün malzemeleri, atölyenin levhaları ve kenar bantları (aşağıda
  "Levha stoku ve malzemeler" ve "Kenar bantları").
- **3B**, **Ön**, **Üst**, **Yan**: 3B görünümü çevirir. **Kapaklar** kutusu kapakları gizler; içini görürsünüz.
- **Mobilya türü**: **Levha mobilya** ya da **Mutfak**. Levha mobilyada yol **Dolap**'tır (ölçüleri ve şablonuyla).
  Masif mobilya, **Tuval** ve **Bağlı parça** deneyseldir ve varsayılan olarak gizlidir (aşağıda "Gizli menüler");
  açılınca üst sırada **Masif mobilya** da çıkar, levha mobilyanın altında **Dolap / Tuval / Bağlı parça** satırı
  görünür. Mobilya türü seçimi adımların üstündedir.
- Numaralı adımlar: **1. Dolap tipi ve adı**, **2. Dış ölçüler**… (dolapta 12 adım; aşağıda "Dolap formunun
  adımları"). Adım başlıkları ince şeritlerdir: kapalı adım beyaz, solunda mavi bir kenar; açık adım mavi, solunda
  turuncu bir kenar. Her seferinde bir adım açık kalır. Bir adımın başlığına tıklayınca o adım açılır, öbürleri
  kapanır; açılan adımın başlığı panelin en üstüne oturur, alanları hemen altında görünür. Bu, son adımlarda da,
  Mutfak ve masif mobilya panellerinde de böyledir.
- Açık adımın altında **Sonraki adım: …** bir bağlantı gibi durur; tıklayınca sıradaki adım açılır.
- Sarı kutu (küçük): tıkladığınız alanın açıklaması.
- En altta büyük düğmeler. Yeni dolapta yalnız **＋ Dolabı ekle**; bir dolabı düzenlerken önce (geniş)
  **✓ Değişiklikleri uygula**, yanında **＋ Dolabı ekle** (formdaki değerlerle bir dolap daha, öbür dolapların yanına;
  seçili dolap olduğu gibi kalır).
- **✓ Değişiklikleri uygula** durumunu renginden anlarsınız: formu değiştirdiyseniz (seçili dolap formdan farklıysa)
  yeşil ve belirgindir, basmanız beklenir. Form dolapla aynıysa beyaz ve kesik çizgilidir, "boşta" görünür; yine de
  basılabilir ve dolabı yeniden kurar. Kullanılamadığında (seçili dolap yokken) gridir.
- **Dar panel**: panel 370 piksele kadar daraltılabilir. Resimli düğmeler yalnız resmi ya da alt yazısı kadar geniştir;
  panel daralınca resimli düğmeler, yazılı düğme satırları (kavela, Minifix ölçüleri) ve kulp galerisi bir alt satıra
  akar. Uzun bir şablon adı ortasından "…" ile kısalır.

### Menüler, araç çubukları ve Komut bul

**Freeniture** menüsü ve araç çubukları işin sırasıyla dizilir. Menüde en üstte **Komut bul…**, **Freeniture
paneli** ve **Dolaplar ve parçalar** durur; altında **Proje** (yeni, aç, kaydet), **Tasarım** (dolap ekle, uygula,
kopyala, sil, kavisli kenarlar; malzeme yönetimi, kenar bantları, levha stoku; şablonlar), **Delikler ve
bağlantılar**, **Görünüş** (3B görünüm, X-Ray, Arkadan Seç, Aç / kapat, ölçme), **Çıktılar** (**Çizimler ve
listeler**, **Üretime gönder…**, **CNC programları…**, **Paketleme**), **Ayarlar** ve **Yardım**. Araç çubukları da
aynı sıradadır: Freeniture (proje ve pencereler), Tasarım, Görünüş, Çıktılar (yalnız **Çizimler ve listeler** ve
**Üretime gönder…**) ve Yardım (**Komut bul…**, **⚙ Ayarlar ve yönetim…**, **Sade arayüz**, **Dersler**,
**Kılavuz**).

**Komut bul…** (**Ctrl+Shift+P**) bir arama penceresi açar: "Ne yapmak istiyorsunuz? Etiket, CNC, kapak boşluğu,
X-Ray…". Bir iki kelime yazın; komutlar, çıktı sekmeleri, dolap formunun ayarları ve **⚙** ayarları Türkçe ya da
İngilizce, Türkçe harfler olmadan da ("kapak boslugu") bulunur. ↑ ↓ ile seçin, **Enter** komutu çalıştırır ya da
bulunduğu yeri (sekmeyi, form adımını, ayar sayfasını) açar; **Esc** kapatır.

**Çizim PDF**, **Delik planı PDF**, **Üretim raporu**, **Render**, **STEP** gibi tek tek çıktı düğmeleri menüden ve
araç çubuğundan kalktı: işleri **Çizimler ve listeler**'in sekmelerinde, seçenekleriyle birlikte durur; Komut bul
onları da bulur.

### Dolaplar ve parçalar: sağdaki pencere

Projenin dolapları ve ürün ağacı soldaki panelde değil, FreeCAD'in sağında tek bir pencerededir: **Freeniture:
dolaplar ve parçalar**. Soldaki panelde yalnız adımlar ve **Bu parça** kalır.

- Üstte dolap listesi ve **＋ Yeni dolap**, **Kopyala**, **Sil** düğmeleri.
- Altında ürün ağacı: projedeki her dolap ve parçaları: dolap › Gövde, Raflar, Kapaklar,
  Çekmeceler (her çekmece klapası ve kutusuyla), Dolgular, paneller ve tezgâh › parça. Her parçanın yanında kesim
  ölçüsü (büyükten küçüğe, kalınlık en sonda) ve malzemesi.
- Ağaçta bir parçaya tıklayınca o dolap seçilir, **Bu parça** açılır ve parça 3B'de seçilir; dolaba tıklayınca
  dolap seçilir (form açılır). 3B'de tıklanan parça ağaçta da işaretlenir.
- Pencere FreeCAD'in her penceresi gibi sürüklenip başka yere konabilir ya da başlığına çift tıklanıp ayrı (yüzen)
  pencere yapılabilir; FreeCAD yerini hatırlar. Freeniture araç çubuğundaki (ve menüdeki) **Dolaplar ve parçalar**
  düğmesi onu açar ya da kapatır.
- Ağaçta şimdilik yalnız dolaplar vardır (masif parçalar, bağlı parçalar ve tuval yok); kulp, menteşe ve ray gibi
  donanım da ağaçta yoktur.

### Yeni panel (deneme): dolabın genel görünümü

**⚙ ▸ Arayüz**'de **Yeni panel (deneme)** açılınca panel önce dolabın genel görünümünü gösterir. Varsayılan
olarak kapalıdır; kapalıyken panel yukarıda anlatıldığı gibidir.

- En üstte **Neyi değiştirmek istersin? Bir ayar ara…**: bir ayarın adını yazınca (Genişlik, Kapak boşluğu …) o
  ayarın adımı açılır ve imleç ayara gider; "Adım: …" satırları adımı açar.
- **Dolap: …** seçicisi projenin dolapları arasında geçer; **＋ Yeni dolap** boş forma döner. Uygulanmamış bir
  değişiklik varsa geçmez, önce uygulamanızı ya da geri almanızı söyler; değişiklik kaybolmaz.
- Dolabın önden çizimi: kapaklar mavi, çekmeceler turuncu. Modeldeki bir dolapta bir parçaya tıklamak **Bu parça**'yı
  açar; yeni dolapta o parçayı ayarlayan adımı açar.
- **Genişlik / Yükseklik / Derinlik** çipleri **Dış ölçüler** adımını o ayarla açar.
- Her adım bir karodur: adı ve kısa özeti (Kapak ve çekmeceler karosu boşluklardaki kapak ve çekmeceleri de sayar). Tıklayınca adımlar bildiğiniz hâliyle açılır; üstteki **‹ Genel bakış** geri götürür.
- Alttaki **✓ Değişiklikleri uygula / ＋ Dolabı ekle** ve uyarılar iki görünümde de aynı yerdedir.

### Çizimler ve listeler

Üstteki araç çubuğunda **Çizimler ve listeler** düğmesine basın. Büyük bir sekme açılır.

![Çizimler ve listeler sekmesi](guide/07_outputs_drawing.png)

Sekmeler işin sırasıyla dizilir: **Teknik çizim**, **Teknik resim** (paftalar), **Patlatılmış görünüm**, **Montaj
kılavuzu**, **Kesim listesi**, **Levha planı**, **Delikler**, **Aksesuar**, **Paketleme**, **Maliyet**, **Üretim**,
**Masif ahşap** (deneysel, gizliyken görünmez), **Oda** ve en sonda **Render**. Sekmelerin üstünde, her sekmeden
erişilen iki düğme durur: **CNC programları…** (aşağıda "CNC dosyaları") ve **Üretime gönder…** (aşağıda "Üretime
gönder"). Panelde bir değer değiştirdiğinizde çizim hemen değişir. Alttaki kutuda yapılan işler sırayla yazılır.

### 3B görünüm

Modele dönmek için araç çubuğunda **3B görünüm**'e basın. Dolabın her levhası FreeCAD'de ayrı bir parçadır.

![FreeCAD'de bir dolap (bu resim FreeCAD'den alındı)](cabinet_preview.png)

> İpucu: 3B görünümde bir levhaya tıklayın. O levhanın dolabı panelde seçilir.

Yeni bir dolap (mutfak, şablon ya da masif ürün) eklenince 3B görünüm öne gelir, izometrik görünüme
döner ve her şeyi ekrana sığdırır.

### Ölçmek: Dolap ölçüsü ve Şerit metre

FreeCAD'i bilmeyenler için iki ölçme düğmesi araç çubuğunda (Freeniture) ve **Freeniture ▸ Görünüş** menüsündedir.
İkisi de modeli değiştirmez.

- **Dolap ölçüsü** (kısayol **M, S**): seçili dolabın (seçili dolap yoksa bütün dolapların) dış eni, derinliği ve
  yüksekliği 3B görünümde dolabın yanına ölçü çizgisi olarak çizilir. Kapak ve süpürgelik dahil bütün levhalar
  sayılır. Panelin mesajlarında da yazar: "Alt dolap 1: En 800 · Derinlik 578 · Yükseklik 720 mm". Yeniden basınca
  ölçüler gider; bu arada başka bir dolap seçtiyseniz onun ölçüsü çizilir.
- **Şerit metre** (kısayol **M, T**): ilk noktaya tıklayın, fareyi oynatın (kesik çizgili şerit
  imleci izler, uzunluğunu gösterir), ikinci noktaya tıklayın. Mesafe çizili kalır; panel uzunluğu ve X, Y, Z
  farklarını yazar: "Mesafe: 845,2 mm · X 600 · Y 0 · Z 595,3". Şerit tam bir eksene paralelse "X yönünde" gibi yazar
  ve şerit o eksenin rengini alır (X kırmızı, Y yeşil, Z mavi).
- Şerit metrede imleç bir noktaya 12 piksel yaklaşınca nokta yakalanır: uç nokta (yeşil), orta nokta (camgöbeği),
  kenar üzerinde (kırmızı), yüzey üzerinde (mavi).
- Yeni bir tıklama yeni bir ölçü başlatır. **Esc**, sağ tık ya da düğmeye yeniden basmak aracı bitirir; çizgiler
  gider. Şerit metre açıkken tıklamalar parça seçmez.

### İçini görmek ve arkadakini seçmek: X-Ray, Arkadan Seç, Aç / kapat

**Freeniture ▸ Görünüş** menüsünde (ve araç çubuğunda **3B görünüm**'ün yanında) dört düğme var. Hiçbiri modeli
değiştirmez; yalnız görünüşü ve seçimi etkiler.

- **X-Ray** (kısayol **X, R**): mobilyanın görünen parçaları %75 şeffaf olur. Yeniden basınca her parça kendi
  şeffaflığına döner. Gizli parçalar, referans hacimler, oda ve yardımcılar değişmez. Açık bırakırsanız hatırlanır
  (FreeCAD kapanıp açılınca da): yeniden kurulan parçalarda, yeni deliklerde, komutlardan sonra ve başka belgeye
  geçince açık kalır. Dosyaya kaydedilmez.
- **Akıllı X-Ray** (**X, A**): yalnız seçili parçanın önündeki parçalar %80 şeffaf olur; seçim ya da bakış yönü
  değişince yenilenir. Yeniden basınca kapanır.
- **Arkadan Seç** (**X, S**): basın, sonra seçmek istediğiniz yere tıklayın. İmlecin altındaki her şey (parça, yüz,
  kenar, köşe) önden arkaya listelenir; seçtiğiniz, normal bir tıklama gibi **Bu parça**'yı, **Bağlı parça**'yı ya da
  **Tuval**'i açar. FreeCAD 1.1'de FreeCAD'in kendi **Clarify Selection** penceresi açılır.
- **Shift+tık** (Freeniture tezgâhında): imlecin altındaki parçanın arkasındaki parçayı (bütün parçayı, yüzünü değil)
  seçer. Aynı yere yeniden Shift+tık bir arkasını, en arkadakinden sonra yine öndekini seçer. Panelde
  "… seçildi (imlecin altındaki 3 parçadan 2.)" yazar. Başka tezgâhlarda Shift'e dokunulmaz.
- Shift+tık ya da Arkadan Seç arkadaki bir parçayı seçince önündeki parçalar %80 şeffaf olur, seçilen parça görünür.
  Seçim değişince ya da boş bir yere tıklayınca hepsi kendi görünüşüne döner. Her gezinme stilinde (TinkerCAD,
  CAD…) çalışır.
- **Şeffaf parçanın içinden tıklamak**: Akıllı X-Ray ya da Shift+tık / Arkadan Seç bir parçanın önündekileri şeffaf
  yaptığında, şeffaf parçaya düşen tıklama arkasındaki ilk görünen parçayı seçer; **Ctrl+tık** onu seçime ekler
  (yeniden Ctrl+tık çıkarır). Böylece kapağın arkasındaki iki rafı Ctrl+tık ile birlikte seçersiniz. Düz X-Ray'de her
  şey şeffaf olduğu için tıklama öndekini seçer.
- **Aç / kapat** (**X, O**): kapakları ve çekmeceleri yalnız 3B görünümde açar. Kapak menteşe kenarından 90° dışarı
  döner, çekmece kutusunun boyunun %70'i kadar dışarı kayar; kulplar ve camlar onlarla gelir; sürgülü kapaklar yana
  kayar. Seçili kapak ya da çekmece varsa yalnız onlar, yoksa belgedeki hepsi açılır; yeniden basınca kapanır.
  Model, Geri al geçmişi, teknik resim, kesim listesi ve CNC dosyaları değişmez (hep kapalı çizilir); dosyaya da
  yazılmaz. Dolabı formdan değiştirirseniz açık olanlar yeni ölçüleriyle açık kalır. Açık bir çekmecenin kutu
  levhalarına tıklayıp **Bu parça** ile değiştirebilirsiniz.

Kısayolları **Araçlar ▸ Özelleştir ▸ Klavye**'den değiştirebilirsiniz.

### Sade arayüz

Freeniture açılınca FreeCAD'in uzmanlara yönelik panelleri ve araç çubukları gizlenir. Ekran sade kalır.
Hepsini geri getirmek için araç çubuğunda **Sade arayüz**'e basın. Bir daha basınca yine gizlenir.
FreeCAD'in **Geri al** düğmesi her zaman görünür kalır.

### Dersler

Araç çubuğundaki **Dersler** düğmesi (**Freeniture · Yardım** araç çubuğunda) ya da **Freeniture ▸ Yardım ▸ Dersler…**
kısa dersleri listeler: ilk dolabınız; kapaklar, çekmeceler ve tek bir parça; bir mutfak; atölyeye göndermek; masif
bir masa; üretici menteşeleri ve inç; nişe bağlı bir raf; kendi şablonunuz. Masif masa, nişe raf ve kendi şablonunuz
dersleri deneysel özellikleri anlatır; deneysel özellikler gizliyken listede görünmez (aşağıda
"Gizli menüler").

Düğmenin simgesi size yol gösterir: bitmemiş ders varken turuncu **!** rozetli mavi bir kep, bütün dersler bitince
yeşil, onay işaretli bir kep. Fareyi üstünde tutunca da "bitmemiş dersler var" ya da "bütün dersler bitti" yazar.

![İki Dersler simgesi: bitmemiş ders var, bütün dersler bitti](guide/54_lessons_icon.png)

![Dersler](guide/33_lessons.png)

Birini seçip **Başla**'ya basın. Ders kendi projesini açar; sizin projelerinize hiç dokunmaz. Panelin üstündeki
yeşil kutu ne yapacağınızı söyler, turuncu çerçeve nerede yapacağınızı gösterir. **İleri** yalnızca adım gerçekten
yapılınca yanar (ders modelin kendisine bakar).

![Bir ders adımı](guide/34_lesson_step.png)

- **◂ Geri** bir önceki adımı yeniden gösterir.
- **Dersten çık** derse ara verir; dersin projesi kaydedilir, sizin projeniz geri gelir. Listede **Kaldığım
  yerden devam et** dersi oradan sürdürür; FreeCAD kapatılıp açılsa bile.

### Resimli ipuçları

Fareyi **Kapak boşluğu**, **Kapak bindirmesi**, baza, arkalık, raf delikleri, birleştirme ya da tezgâh taşması
gibi bir alanın üstünde biraz tutun: küçük bir çizim onu tek cümleyle anlatır.

![Kapak boşluğunun ipucu](guide/35_tip_gap.png)

Sade arayüz kapalıyken ipucu ustalar için ölçüleri de verir (standart, hesap):

![Minifix ipucu, ölçüleriyle](guide/36_tip_cam_lock.png)

Klavyeyle: imleç alandayken **Ctrl+F1**'e basın. Yardım resimleri FreeCAD'in koyu temasında da açık zeminde, koyu
çizgiyle görünür.

---

## 3. İlk dolabım

Bir mutfak alt dolabı yapalım: 800 mm genişlik, iki raf.

### Proje ve şablon

1. Araç çubuğunun başındaki **Yeni proje**'ye basın.
2. **1. Dolap tipi ve adı** adımında **Şablon** düğmesine basın. Bir menü açılır: **Boş başlangıçlar ▸**,
   **Mutfak ▸**, **Mutfak üst dolapları ▸** … Fareyi bir grubun üstüne getirince o grubun modelleri yanında açılır.
3. **Mutfak ▸ Kapaklı alt dolap**'ı seçin. Form hemen dolar; başka bir düğmeye basmanız gerekmez. Düğmede artık
   "Mutfak ▸ Kapaklı alt dolap" yazar. Menüyü yeniden açınca seçili şablon mavi bir noktayla ve kalın görünür.
4. **Dolap adı** kendiliğinden yazılır. İsterseniz değiştirin.

![Şablon seçildi, form doldu](guide/02_template.png)

> İpucu: Şablon yalnız formu doldurur. FreeCAD'deki model **＋ Dolabı ekle**'ye basana kadar değişmez.

Şablon menüsünün grupları:

- **Boş başlangıçlar**: **Boş gövde (rafsız)**, **Boş gövde (raflı)**.
- **Mutfak**: **Kapaklı alt dolap**, **Bir çekmeceli, kapaklı alt dolap**, **3 çekmeceli alt dolap**, **4 çekmeceli
  alt dolap**.
- **Mutfak üst dolapları**: **Mutfak üst dolabı**, **L köşe üst dolabı**, **Kör köşe üst dolabı**.
- **Mutfak köşe dolapları**: **L köşe alt dolabı**, **Kör köşe alt dolabı**.
- **Gardıroplar**: **Gardırop gövdesi**, **Sürgülü gardırop, 2 kapak** (aşağıda "Sürgülü kapaklar").
- **Kitaplık ve raflar**: **Kitaplık**, **Çekmeceli ve kapaklı kitaplık**, **Duvar rafı**.
- **Yatak odası ve salon**: **Çift kişilik yatak (160×200)**, **Komodin**, **Şifonyer**, **TV ünitesi**.
- **Masa ve bank**: **Çalışma masası**, **Panel ayaklı yemek masası**, **Ayaklı yemek masası**, **Bank**.
- **Kendi şablonlarım** kendi alt menüsündedir; kaydetme ve yönetme komutları da orada (aşağıda "Kendi şablonunuz").

Bazı eski şablonlar menüden çıktı, çünkü menüdeki bir şablondan birkaç ayarla yapılabiliyorlar: Shaker mutfak alt
dolabı, Gola çekmeceli alt dolap, kulpsuz üst dolap, ara dikmeli gardırop, 3 kapaklı sürgülü gardırop, ara dikmeli
açık kitaplık, tek kişilik yatak, profil kulplu çekmece dolabı, gömme kapaklı konsol ve sehpa. Eski belgeleriniz ve
ajan komutları onları hâlâ tanır; dolaplarınız değişmez.

Masa, bank, duvar rafı ve yatak da birer dolaptır: aynı form, aynı adımlar (aşağıda "Masa, bank ve yatak").

### Genişlik

1. **Sonraki adım: Dış ölçüler**'e tıklayın.
2. **Genişlik** kutusuna tıklayın, **800** yazın ve **Enter**'a basın. Şablon 600 mm idi; şimdi 800 mm.
3. Küçük ayarlar için kutunun yanındaki **−** / **+** düğmelerini kullanın: her basış 10 mm değiştirir.

![Dış ölçüler adımı](guide/03_dimensions.png)

Ölçüler milimetredir (mm). Sıra **Yükseklik**, **Genişlik**, **Derinlik**'tir; her birinin yanındaki küçük kutu
resmi ölçtüğü kenarı gösterir. **Genişlik** soldan sağa, **Yükseklik** yerden üste (baza dahil), **Derinlik** önden
arkaya ölçülür (arkalık dahil). Kapaklar öne eklenir.

### Raflar

1. **Sonraki adım: Raf ve dikmeler**'e tıklayın.
2. **Raf sayısı** satırında **+**'ya basın: 2 adet.

![Raf ve dikmeler adımı](guide/04_shelves.png)

### Dolabı ekle

1. En alttaki mavi **＋ Dolabı ekle** düğmesine basın.
2. Dolap 3B görünümde belirir ve sağdaki **Freeniture: dolaplar ve parçalar** listesine girer.
3. Mavi şeritte **✎ Düzenlenen: Kapaklı alt dolap 1** yazar. Artık bu dolabı düzenliyorsunuz.

![Dolap eklendi](guide/05_added.png)

### Değiştir ve uygula

1. **2. Dış ölçüler** adımını açın.
2. **Genişlik**'i 900 mm yapın.
3. Altta "Form değişti" yazar ve **✓ Değişiklikleri uygula** yeşil olur. Model henüz değişmedi.
4. **✓ Değişiklikleri uygula**'ya basın. Model 900 mm olur; düğme yeniden beyaz, "boşta" görünür.

![Değişiklik uygulanmayı bekliyor](guide/06_change.png)

> İpucu: Yanlış bir şey yazdıysanız **✓ Değişiklikleri uygula**'ya basmadan önce
> **Değişiklikleri geri al** yazısına tıklayın. Form eski haline döner.

### Geri al

Uyguladığınız bir değişikliği beğenmediniz mi?

1. FreeCAD'de **Düzenle ▸ Geri al**'a basın (ya da **Ctrl+Z**).
2. Model bir önceki hale döner. Panel de kendiliğinden düzelir.
3. Geri aldığınızı yeniden yapmak için **Ctrl+Y**'ye basın.

### İkinci dolap ve kayıt

1. **Freeniture: dolaplar ve parçalar** penceresinde **＋ Yeni dolap**'a basın. Form yeni dolap için hazırlanır.
2. Bir şablon seçin ve **＋ Dolabı ekle**'ye basın. Yeni dolap öncekinin yanına dizilir, arkası öncekinin arkasıyla
   aynı çizgide durur.
3. İş bitince araç çubuğundaki **Kaydet**'e basın. Bir ad verin. Proje `.FCStd` dosyası olarak saklanır.

**Kopyala** seçili dolabın aynısını yanına ekler. **Sil** önce sorar; **Geri al** silineni geri getirir.

Bir dolap seçiliyken **＋ Dolabı ekle**'ye basarsanız da yeni dolap seçili dolabın yerine değil, öbür dolapların
yanına eklenir. Adını kendisi alır: seçilen şablonun adı ve sıradaki numara (ör. "3 çekmeceli alt dolap 2").

### Konum: dolaplar yan yana

**11. Konum (birden çok dolap için)** adımı dolabın projedeki yerini sorar.

- **Arka sol köşe, X** ve **Arka sol köşe, Y**: dolap gövdesinin arka sol köşesinin yeri. **Yerden yükseklik (Z)**
  ve **Dönüş** de buradadır. **Dönüş** dört küçük karodur (0°, 90°, 180°, 270°); resimde dolabın önü mavi çizgidir.
- Projede köşesi solda olan bir köşe dolabı varsa **Sonraki dolap** iki karoyla sorulur: **Bu duvar** ya da **Diğer
  duvar** (köşeden üstten bakış resmi); sıra köşe dolabının öbür duvarında da başlayabilir.
- Y'si aynı olan dolapların arkası aynı düzlemdedir. Böylece 320 mm derin bir üst dolap ile 560 mm derin bir alt
  dolabın arkaları duvarda birleşir; önleri birleşmez.
- **Yan yana otomatik diz** açıkken X ve Y'yi Freeniture verir: yeni dolap aynı yükseklikteki dolapların yanına,
  arkası onların arka çizgisine konur.
- Elle verdiğiniz yerde başka bir dolap varsa yeni dolap onun yanına konur; panel bunu söyler.
- Bir dolap genişleyince sağında ona değen dolaplar itilir: yükseklikleri örtüşen bütün dolaplar (boy dolabının
  yanındaki üst dolap da). Aynı arka çizgide duran dolaplar birlikte kayar.
- Ajan komutları (yapay zekâ ajanı) eskisi gibi dolabın kendi başlangıç noktasını, yani gövdenin ön sol alt köşesini
  kullanır. Ajanın yeri verilmeden eklediği dolabın arkası da öbürlerinin arka çizgisine gelir.

### Dolap formunun adımları

Dolap formu 12 adımdır. Her adım bir konuyu sorar; kapalı adımın başlığında seçtikleriniz kısaca yazar.

1. **Dolap tipi ve adı**: şablon ve dolabın adı.
2. **Dış ölçüler**: **Ne yapılıyor** (dolap, masa ya da yatak), yükseklik, genişlik, derinlik; köşe dolabında
   biçim, köşe ve **Köşe donanımı**.
3. **Raf ve dikmeler**: dolabın küçük önizlemesi ve **▦ Raflar ve dikmeler…**, raf sayısı, **Raflar neyin
   üzerinde**, **Pim delikleri**, **Raf aralığı**, ara dikmeler ve bölmeler.
4. **Kapak ve çekmeceler**: dolabın küçük önizlemesi ve **▦ Kapak ve çekmeceler…**; **Kapaklar** başlığı altında
   kapak sayısı, **Menteşeli** ya da **Sürgülü**, **Açılış ve görünüm** (açılış yönü, kapak bindirmesi ve kapak
   boşluğu, kapak tipi, **CNC kapak deseni**) ve **Menteşeler**; **Çekmeceler** başlığı altında çekmece sayısı ve
   yeri, klapa yükseklikleri, **Çekmece rayları**, **Raf aralarına** ve **Çekmece kutusu**.
5. **Baza ve ayak**: dolap yerde mi, bazada mı, ayaklarda mı.
6. **Aksesuarlar**: kapak ve çekmece kulpları.
7. **Bağlantı ve delikler**: gövde bağlantısı, kavela ve minifix ölçüsü, delik şablonu.
8. **Malzeme ve kalınlıklar**.
9. **Arkalık** (masada ve yatakta yalnız kuşaklar).
10. **Dolgular ve tezgâh**.
11. **Konum (birden çok dolap için)**: **Arka sol köşe, X** ve **Arka sol köşe, Y** (aşağıda "Konum: dolaplar yan
    yana").
12. **Üst ve alt tabla** (en sonda): üst ve alt tablanın yanlara göre yeri ve çıkıntıları.

Ayrı bir **Çekmeceler** adımı artık yoktur: çekmeceler **4. Kapak ve çekmeceler** adımındadır, bu yüzden ondan
sonraki adımların numarası bir azaldı. Formdaki kapak haritası ve raf arası (boşluk) haritası da kalktı; onların işi
**Raflar, dikmeler, kapaklar ve çekmeceler** penceresindedir (aşağıda). 3. ve 4. adımın başında dolabın küçük bir
önizlemesi durur: bir boşluğa tıklamak pencereyi o boşluk seçili açar.

Formun bütün adımlarında seçimler **resimli karolardır**: bir resim, altında tek kelime; uzun açıklama fareyle
üzerine gelince ipucunda çıkar. Az seçenekli satırlar (köşe solda / sağda, cihaz önü, Cabineo rengi, arkalık
türleri …) küçük karolardır. Örnekler:

- **2. Dış ölçüler**: **Ne yapılıyor** (**Dolap**, **Masa**, **Yatak**), **Biçim** (**Düz**, **L köşe**, **Kör
  köşe**), **Köşe** (**Köşe solda**, **Köşe sağda**), **Köşe donanımı** (**Raflı**, **Döner sepet**, **Çekmeli**).
- **3. Raf ve dikmeler**: **Raflar neyin üzerinde** (**Pimli**, **Rafix**, **Gizli**, **Sabit**), **Pim delikleri**
  (**Raf çevresi**, **Boydan boya**), **Cihazın önü** (**Açık**, **Kapaklı**).
- **4. Kapak ve çekmeceler**: kapak sistemi (**Menteşeli**, **Sürgülü**), açılış yönü, bindirme (**Tam**, **Yarım**,
  **Gömme**), kapak tipi (**Düz**, **Çerçeveli**), CNC deseni (**Düz**, **Shaker**, **Derzler**, **Kulp oyuğu**),
  **Köşe kapakları** (**Kapaksız**, **Katlanır**), **Profil birleşimi** (**Düz**, **Gönye**), **Menteşe açısı**
  (95°, 105°, 110°, 165°: açılan kapağın üstten resmi; yalnız menteşe sisteminin verdiği açılar kalır), sürgülü
  kapakta **Kulp** (**Gömme kulp**, **Profil**); çekmece yerleşimi (**Eşit**, **Sabit yükseklik**, **Her biri
  ayrı**), çekmeceler nerede (**Altta**, **Üstte**), **Ray tipi** (**Bilyalı**, **Gizli**, **Metal kutu**), metal
  kutuda **Metal yanaklar** (**Bordürsüz**, **Tek bordürlü**, **Çift bordürlü**) ve **Renk** (**Beyaz**, **Gri**),
  raf aralarındaki çekmecelerin **Klapaları** (**Yüzeyde**, **Gömme**), **Çekmecelerin arasında** (**Sabit levha**,
  **Levhasız**), çekmece tabanı (**Çakma**, **Kanalda**, **Lambalı**).
- **5. Baza ve ayak**: **Dolap neyin üstünde duruyor** (**Yerde**, **Baza**, **Ayaklar**, **Baza + ayak**).
- **6. Aksesuarlar**: kulp (**Çubuk**, **Düğme**, **Profil**, **Bas-aç**, **Gola**) ve kulp hizası (**Üstte**,
  **Ortada**, **Altta**, **Kurala göre**).
- **7. Bağlantı ve delikler**: **Gövde bağlantısı** (**Minifix**, **Konfirmat**, **Kavela**, **Cep vidası**,
  **Açılı**, **Cabineo**, **Kendi**), **Açılı çektirme** (**Plastik**, **Zamak**), **Cabineo rengi** (renk örneği:
  **Beyaz**, **Siyah**).
- **9. Arkalık**: **Arkalık** (**Çakma**, **Kanalda**, **Lambalı**, **Kuşaklı**, **Arkalıksız**), **Arkalık
  bölme** (**Bütün**, **Eşit**, **Her … mm**, **Dikmelerde**, **Ölçülerim**), **Parçalar** (**Yan yana**, **Üst
  üste**).
- **10. Dolgular ve tezgâh**: **Tezgâh deliği** (**Yok**, **Evye**, **Ocak**).
- **11. Konum**: **Sonraki dolap** (**Bu duvar**, **Diğer duvar**) ve **Dönüş** (0°, 90°, 180°, 270°).

**Renkler** de açılır liste yerine renk örnekli küçük karolardır: ayağın **Ayak rengi** ve **Metal ucun rengi**,
kulpların **Renk** satırı. Yalnız seçilen ayak ya da kulp modelinin verdiği renkler gelir; metaller parlak, ahşaplar
damarlı çizilir. Uzun adlar kısalır (**Paslanmaz**, **Mat siyah**, **Kayın**); tam adı ipucundadır.

Liste ya da sayı olarak kalanlar: bölme genişlikleri, raf sayısı ve aralık kipleri, duvar numarası, ayak çubukları,
kavela ve minifix ölçüleri, metal kutunun taşıması (40 / 65 kg), **Menteşe sistemi** ve **Çekmece rayı sistemi**
listeleri ve **Tezgâh malzemesi** (malzeme listesinden gelir, elle de yazılır, stok notu taşır).

Karolu satırlarda satırın adı karoların üstündedir. Uyarılar (⚠) eskisi gibi tam yazılır. Açı karoları ekran
okuyucuya "Menteşe açısı 95°", "Dönüş 90°" diye okunur.

Adımların sırasını değiştirebilir, kullanmadıklarınızı gizleyebilirsiniz (aşağıda "Menü düzeni").

### Raf aralığı: eşit ya da ölçülü boşluklar

**3. Raf ve dikmeler** adımında **Raf aralığı** iki yol sorar: **Eşit aralık** (eskisi gibi: raf sayısını verirsiniz,
raflar eşit dağılır) ya da **Ölçülü boşluklar**.

**Ölçülü boşluklar**da her bölmenin boşlukları listelenir; listede en üstteki boşluk önce gelir, dolapta durdukları
gibi.

- Bir boşluğa ölçü yazın (örneğin 300 mm) ya da 0 bırakın. 0 **eşit pay** demektir: ölçü verilmeyen boşluklar kalan
  yeri eşit paylaşır.
- **÷** kutusu bir boşluğu eşit boşluklara böler (aralarına raf girer).
- **＋ Raf** üste bir boşluk ekler, **✕** bir boşluğu kaldırır, **Eşit aralık** aynı sayıda rafı eşit dağıtır,
  **Her bölmede aynı** bu düzeni öbür bölmelere kopyalar.
- Yanda bölmenin ölçekli resmi durur: her boşluğun net yüksekliği yazılıdır, eşit paylar açık mavidir. Resimde bir
  boşluğa tıklayınca listedeki satırı seçilir.
- Resmin altındaki kutuya düzeni yazarak da verebilirsiniz: `300 = = 400` (alttan 300, iki eşit pay, 400), `= 900/3`
  (üstteki 900 mm üç eşit boşluk), `=/2`. Hiç `=` yoksa kalan yer en üste gider (`300 400` → `300 400 =`). Sığmayan
  bir düzen nedenini söyler.
- Boşluklardaki çekmeceler, boşluklara konan kapaklar ve tek bir rafın **Bu parça** ile taşınması bu düzenle
  birlikte çalışır.

**Menteşe-raf çakışması.** Delik motoru rafa ya da sabit tablaya denk gelen menteşeyi kendiliğinden raftan kaçırır.
Kaçıramazsa uyarı hem bu adımda hem **4. Kapak ve çekmeceler ▸ Menteşeler** altında çıkar: "Mevcut ayarlar menteşe-raf
çakışmasına neden oluyor (Raf 1, Raf 6). Lütfen raf sayısını ya da menteşe mesafelerini kontrol edin." Yanındaki
**Hızlı ayar…** bu dolapta denenmiş, bütün menteşeleri kurtaran menteşe mesafelerini ve raf sayılarını listeler (en
yakını önce). Seçtiğiniz öneri forma yazılır; model **✓ Değişiklikleri uygula** ile değişir. Hiçbiri kurtarmıyorsa
**Bu parça**'da rafı taşımanız ya da kapağın menteşe sayısını değiştirmeniz önerilir.

### Raflar neyin üzerinde: pim, Rafix, gizli taşıyıcı, sabit

**3. Raf ve dikmeler** adımında **Raflar neyin üzerinde** satırı rafların nasıl taşınacağını dört resimli karoyla
sorar: **Pimli**, **Rafix**, **Gizli**, **Sabit** (uzun adları ipucunda). Altında seçtiğinizin kısa açıklaması
yazar.

![Raf ve dikmeler adımı, Rafix seçili](guide/52_shelves.png)

- **Pimli** (Raf pimi, ayarlanır): raf Ø5 pimlere oturur; sonradan 32 mm'lik deliklerde yeri değişir.
- **Rafix** (Rafix bağlantı, kilitli, ayarlanır): rafın altındaki gövde yandaki cıvataya kilitlenir; raf sıkı durur, yine
  32 mm'lik adımlarla taşınabilir. Delikler Häfele Rafix 20 (ve Rafix TAB) verilerine göredir: her raf ucunun altında
  Ø20 bir yuva (16 mm rafta 12,7 mm derin, raf her mm kalınlaştıkça 0,5 mm daha derin; 18 mm rafta 13,7 mm), merkezi
  yan dikmeden 9,5 mm içeride. Yuva rafın ucuna açılır, cıvata oradan girer. Yan dikmede raf kalınlığının ortasında
  Ø5×12 cıvata deliği, ön ve arka kenardan 37 mm'deki sistem sıralarında.
- **Gizli** (Gizli raf taşıyıcı, görünmez): yanda ve raf ucunda çelik çubuk; dışarıdan hiçbir şey görünmez. Yanda
  Ø8×10, raf ucunda kalınlığın ortasında Ø8×30 delik, aynı sıralarda.
- **Sabit** (gövde gibi bağlı): raf yanlara dolabın gövde bağlantısıyla (minifix, konfirmat…) bağlanır.

**Pim delikleri** pim, Rafix ve gizli taşıyıcıda iki küçük karoyla sorulur:

- **Raf çevresi** (Rafların çevresinde; eskisi gibi): yalnız rafların çevresine delik açılır. **Ayar deliği (her
  yöne)** rafın altında ve üstünde kaç ek delik açılacağını sorar (32 mm arayla). Yeni dolaplarda 1'dir (rafın altında
  ve üstünde birer ek delik); isterseniz artırın. Eski projeler kendi değerini korur.
- **Boydan boya** (Boydan boya, 32'lik sistem): her bölmede, rafsız bölmeler de dahil, yanlar alttan üste 32 mm'de
  bir delinir; raf sonradan istenen yüksekliğe takılır. **İlk delik alttan** (ilk deliğin merkezinin alt tablanın iç
  yüzünden yüksekliği) ve **Son delik üstten** (son deliğin merkezi üst tablanın en az bu kadar altında; sıra sığan
  son 32 mm adımında biter) sorulur; ikisi de varsayılan 32 mm'dir (10–500 mm). Her raf kendi deliğini korur; rafın
  deliğine 32 mm'den yakın düşen sıra deliği atlanır.

- Rafix ve gizli taşıyıcı en az 16 mm kalınlıkta raf ister; daha ince rafta uyarı çıkar. L köşe dolabında yalnız pim
  ya da sabit raf olur.
- Tek bir rafa dört seçenekten birini **Bu parça ▸ Raf taşıma** ile verirsiniz (aşağıda "Bir parçayı değiştirmek").
- Aksesuar listesinde raf başına 4 **Rafix 20 bağlantı gövdesi** ve 4 **Rafix 20 bağlantı cıvatası** ya da 4
  **Gizli raf taşıyıcı Ø8** çıkar; delik notlarında nasıl delineceği yazar.
- Bu delikler delik planına, CNC dosyalarına (raf ucundaki yatay delikler yatay delmeye) ve patlatılmış görünüşe
  (yeşil renklerle) girer.

### Raflar ve dikmeler penceresi: aralıkları yeniden bölmek

Raflar, dikmeler, kapaklar ve çekmeceler tek bir pencerede düzenlenir: **Raflar, dikmeler, kapaklar ve
çekmeceler**. Pencere iki sekmelidir: **Raf ve dikmeler** ve **Kapak ve çekmeceler**. **3. Raf ve dikmeler**
adımındaki **▦ Raflar ve dikmeler…** düğmesi pencereyi ilk sekmesiyle, **4. Kapak ve çekmeceler** adımındaki **▦ Kapak
ve çekmeceler…** ikinci sekmesiyle açar; adımların başındaki küçük önizlemede bir boşluğa tıklamak da pencereyi o
boşluk seçili açar. Dolap önden ve ölçekli çizilir. Her boşluk net ölçüsüyle görünür.

Araçlar ikon karolardır (resim, altında kısa adı; ne yaptığı ipucunda). Seçime uymayan araç gridir; üzerine gelince
neyi beklediğini söyler (ör. "İki ya da daha çok gözü kapatan bir kapak seçin.").

Bir raf aralığı dikey (**ara dikme**) ya da yatay (**ara raf**) yeniden bölünebilir. Yeni boşluklar da yeniden
bölünebilir. Örnek: iki sabit raf arasına bir dikme, onun yanına bir raf.

![Raflar ve dikmeler penceresi](guide/55_interior_shelves.png)

- Bir boşluğa tıklayın. Ctrl+tıklayınca birden çok boşluk seçilir.
- Kaç eşit parçaya bölüneceğini yazıp **Yatay böl** (raf) ya da **Dikey böl** (dikme) karosuna basın.
- Yan yana ya da üst üste boşlukları **Birleştir** birleştirir. İçlerinde levha, kapak ya da çekmece varsa önce
  sorulur; onlar da kalkar.
- **Dıştakini seç**, seçili boşluğu içeren büyük boşluğun hepsini seçer. Böylece onu yanındakiyle
  birleştirebilirsiniz.
- *Yanındaki boşlukların ölçüleri* satırına ölçüleri soldan ya da alttan yazıp **Uygula**'ya basın. Yazım raf
  düzenindeki gibidir: `=` eşit pay, `300` tam 300 mm, `600/3` üçe bölünmüş 600 mm. Boşluk sayısı aynı kalmalıdır.
- **Geri al** ve **Yinele** pencerenin içinde çalışır. **OK** dolabı formda günceller.

**Ara dikme yalnızca sabit rafların üstünde ve altında durur.** Dikme pimli bir rafa basacaksa program sorar: *"Bu
dikme için Raf 2 sabit olmalı. Yapılsın mı?"* Evet derseniz o raf sabitlenir ve öyle kalır: bir daha pime, Rafix'e ya
da gizli taşıyıcıya çevrilemez, dikme kaldırılsa da. Pencerenin çiziminde bu raflar koyu kahve görünür.

- Bölmenin tam boy aralığını yatay bölmek bölmenin kendi rafını ekler; diğer aralıkların ölçüsü değişmez. Üstteki
  aralıkların bölmeleri, kapakları, çekmeceleri ve istisnaları yeni numaralarına taşınır.
- Tam boy bölme dikmesi (bölme sayısı) yine formda ayarlanır.
- Ara dikme alt ve üst levhasına dolabın bağlantı elemanıyla bağlanır (konfirmatta kavela). Sabit ara raf iki
  yanındaki levhaya bağlanır. Pimli ara rafın pimleri yalnız kendi boşluğunun yüksekliğinde delinir. Bir rafın altında
  ve üstünde aynı yerde iki dikme varsa bağlantıları yarım adım kayar.
- Ara levhalar kesim listesinde, delik planında, kesitlerde, patlatılmış görünüşte, CNC çıktılarında ve parça
  numaralarında yer alır: 2U1G2N1 ara dikme, 1H1G2S1N1 ara raf.

**Kapak ve çekmeceler** sekmesi seçili boşluklara kapak, çekmece ve iç donanım koyar (eskiden formdaki kapak
haritası ve raf arası haritasının işi). Çizimde kapaklar mavi görünür; kesik çizgiler menteşe kenarında buluşur.
Çekmeceler turuncu ve kulpludur.

![Kapak ve çekmeceler sekmesi](guide/56_interior_fronts.png)

- **Kapaklar**: **Tek kapak** (seçilenlerin üstüne tek kapak: tam aralıklar seçiliyse yan yana bölmeler de olur; bir
  aralığın boşlukları seçiliyse kapak onların üstüne gelir), **Her birine** (her boşluğa bir kapak), **Çift kanat**
  (ortada buluşan, dış kenarlarından menteşeli iki kapak), **Tek kanat**, **Kapakları birleştir** (bir sıranın ya da
  sütunun kapakları yerine tek kapak), **Gözlere ayır**, **Sıralara ayır** (her sırada, bölmeler boyunca birer
  kapak), **Bölmelere ayır** (her bölmede, gözler boyunca birer kapak) ve **Kapağı kaldır**.
- Seçilen kapağın **Bu kapak** bölümü: kapağın oturuşu (**Yüzeyde**, **Gömme**) ve menteşe kenarı (**Solda**,
  **Sağda**, **Üstte**, **Altta**). Kapağın asılamayacağı kenarlar (boyunca sabit bir levha olmayan) gridir.
- **Çekmeceler ve aksesuarlar**: **Çekmece** (her boşluğa: tam aralığa raf arası çekmece, bölünmüş aralığın boşluğuna
  boşluk çekmecesi), **Askı** (askı borusu), **Sepet** (çekmeli sepet), **Pantolonluk** ve **Çıkar** (çekmeceleri ve
  aksesuarları çıkarır). Askı, sepet ve pantolonluk raflar arasındaki bütün bir göze konur, bölünmüş gözün boşluğuna
  konmaz.
- Sayıyla verilen kapaklar (formdaki **Kapak sayısı**) formda kalır.
- Menteşe kapağın kenarındaki dikey levhaya takılır: yan, bölme dikmesi ya da ara dikme. Bindirme kapak ara dikme ya da
  raf üstünde yarım bindirir (yarım deve boynu), dış kenarlarda tam bindirir. Ara dikmenin iki yüzüne menteşe gelirse
  plakalar buluştuğu yerde yarım adım kaydırılır. Klapa sabit bir ara rafa da takılabilir.
- Çekmecenin rayları boşluğun iki yanındaki levhaya vidalanır. Kapak arkasındaki çekmece iç çekmece olur: 25 mm
  geride ve kulpsuz. Rayların tutunması için yanındaki ara dikme önde olmalıdır. Bu yüzden altındaki ya da üstündeki
  raf geriye alınamaz; **Bu parça** bunu aralıkta zaten göstermez.
- Kapak ve çekmecelerin numaraları: 5D1G3S2 kapak (T3: son boşluk, Y: çift kapağın sağ kanadı), 6F1G3S1S1 çekmece
  klapası, 7B1G3S1S1L çekmece kutusunun parçası.
- Kapağın menteşe tarafı, takılışı ve stili, çekmecenin klapası ve derinliği **Bu parça** sayfasından değiştirilir.
- Henüz yok: bölünmüş boşluklara iç donanım (askı borusu, sepet). Metal kutulu çekmeceler kapak arkasına konamaz.

Hazır örnek: şablon menüsünde **Kitaplık ve raflar ▸ Çekmeceli ve kapaklı kitaplık**.

### Üst ve alt tabla: yeri ve çıkıntısı

**12. Üst ve alt tabla** adımı (eskiden üst tabla **Raf ve dikmeler** adımındaydı) tablaların yanlara göre yerini
sorar. Seçimler yazı yerine dört küçük resimdir; yazısı ipucunda kalır:

1. tabla yanların arasında,
2. yalnız sol yan arada (tabla sol yanın üstünde, sağ yan tabla hizasına kadar),
3. yalnız sağ yan arada,
4. tabla yanların üstünde.

Alt tabla için de aynı dört seçenek vardır (yanların altında). Tek taraflı seçeneklerde o yan kısalır, öbür yan tam
boy kalır; tabla tam boy yana ucundan bağlanır, kısalan yanın ucu tablaya bağlanır.

- **Alt tabla dikmelerin altında**: dikmeler alt tablanın üstüne oturur; alt tablanın önü ve iki ucu bantlanır;
  bağlantılar dikmelerin alt kenarından alt tablanın üst yüzüne delinir. Ayaklı ya da bazasız dolapta seçilir.
  Bazalı dolapta dikmeler bazanın yanından yere indiği için bu seçenek gizlenir ve nedeni yazılır.
- **Üst tabla gövdeden taşsın (çıkıntı)**: önden, soldan ve sağdan çıkıntıyı ayrı ayrı yazarsınız. Kapaklar ve
  klapalar tablanın altında biter; yanındaki dolap çıkıntı kadar kayar (tek **Geri al** adımı). Tezgâh, Gola ya da
  aynı taraftaki dolgu / dekor panelle birlikte olmaz.
- **Alt tabla gövdeden taşsın (çıkıntı)**: önden, soldan, sağdan ayrı ölçüler (0–150 mm). Kapaklar ve klapalar alt
  tablanın üstünden başlar; yandaki dolap yer açmak için kayar; dolgu ya da dekor yan panel çıkıntıyla aynı tarafta
  olamaz.
- Çıkıntı yalnız tablanın yanın üstünde (ya da altında) durduğu taraftan verilir; **Soldan** / **Sağdan** satırı o
  zaman görünür. Çıkıntı satırlarının yanındaki küçük resimler yönünü gösterir.
- **Kapaklar her zaman yan ve orta dikmelere hizalanır**: tablaların yan çıkıntıları kapakların genişliğini ve
  yerini değiştirmez.
- **Çekmeceler eşit kalır**: tabla önden taşınca "Ön yüzü eşit böl"de bütün çekmeceler eşit kalır, "Sabit
  yükseklik"te verilen yükseklik korunur, "Her çekmece ayrı"da 0 bırakılanlar kalanı paylaşır. Çıkıntıyı
  çekmecelerden önce ya da sonra vermeniz sonucu değiştirmez.

### Masa, bank ve yatak

Masa, çalışma masası, sehpa, bank, duvar rafı ve yatak da dolap formuyla yapılır. **2. Dış ölçüler** adımının en
üstünde **Ne yapılıyor** üç karoyla sorulur: **Dolap** (kutu), **Masa** (masa, çalışma masası ya da bank; altsız) ya
da **Yatak** (üstsüz, başlıklı).

- **Masa / bank**: alt tabla yoktur. Tabla iki yanın üstündedir ve yanlar yere basar. **5. Baza ve ayak** adımında
  yalnız **Yerde** ve **Ayaklar** karoları kalır (karolar boşluk bırakmadan kayar). Ayaklar seçilince yanlar kuşak olur; ayaklar
  köşelerde, kuşakların içinde tablanın altına vidalanır (ayak boyu = yükseklik − tabla). Yükseklik satırının adı
  o zaman **Kuşakların altı (ayaklar tablaya kadar çıkar)** olur. Masa dört köşe ayağıyla durur; ortada ayak yoktur.
- Masada ve bankta kapak ve çekmeceler ile aksesuarlar adımları gizlenir; bölme ve köşe yoktur. **9. Arkalık**
  adımı görünür, ama orada yalnız kuşaklar vardır.
- Kuşak yükseklikleri **9. Arkalık** adımındadır (eskiden **Dış ölçüler**'deydi). **Ön kuşak yüksekliği**: masanın
  önlüğü, bankın kuşağı. **Arka kuşak yüksekliği**: çalışma masasının etek paneli (0 = yok). Tabla çıkıntısına
  masada **Arkadan taşma** da eklenir.
- **Yatak**: üst tabla yoktur; şilte yanların arasında alt tablaya yatar. **Ön kuşak** ayak tahtası olur. **Başlık,
  yatağın üstünde** (bu da **9. Arkalık** adımında) başlığın yatağın ne kadar üstüne çıktığıdır (0 = başlık yok, yerine arka kuşak). Başlık yerden
  çıkar, yanlar ve alt tabla başlığa bağlanır. Derin yatakta ayaklar boyuna da sıra sıra dizilir.
- Açık arkalı her dolapta (arkalık **Kuşaklı**) arka kuşak yüksekliği ayarlanabilir; 0 = arkası tamamen açık
  (sehpa). Masa, bank ve yatakta **Arkalıksız** seçeneği sunulmaz; kuşakları gövdenin parçasıdır.
- Ayak modelleri (konik, prizma, kare, metal uçlu, tornalı, firkete, metal konik) 900 mm'ye kadar uzar.
- Delik planı, CNC dosyaları, kesim listesi, aksesuar listesi ve **Bu parça** sayfası bunlarda da dolaptaki gibi
  çalışır; delik notunda "Masa: …" ya da "Yatak: …" satırı çıkar.
- Hazır şablonlar: **Masa ve bank** grubunda Çalışma masası, Panel ayaklı yemek masası, Ayaklı yemek masası, Bank;
  **Kitaplık ve raflar**'da Duvar rafı; **Yatak odası ve salon**'da Çift kişilik yatak ve Şifonyer. Sehpa ve tek
  kişilik yatak artık menüde yok; menüdeki bir şablondan birkaç ayarla yapılır.

### Kapaklar: menteşeli ya da sürgülü

**4. Kapak ve çekmeceler** adımı kapakları ve çekmeceleri birlikte sorar. Adımın başında dolabın küçük önizlemesi ve
**▦ Kapak ve çekmeceler…** düğmesi durur; altında **Kapaklar** ve **Çekmeceler** ara başlıkları. **Kapaklar**
başlığında **Kapaklar** satırı **Menteşeli** ya da **Sürgülü** sorar; sonra **Açılış ve görünüm** (açılış yönü,
bindirme, kapak boşluğu, kapak tipi, CNC deseni) ve **Menteşeler** (aşağıda) gelir. Kulplar **6. Aksesuarlar**
adımındadır.

**Kapakları boşluklara kendiniz koymak** (kapak sayısı 0 iken) artık **Raflar, dikmeler, kapaklar ve çekmeceler**
penceresinin **Kapak ve çekmeceler** sekmesindedir (yukarıda "Raflar ve dikmeler penceresi"): **Tek kapak**,
**Kapakları birleştir**, **Sıralara ayır**, **Bölmelere ayır** …

- Dikdörtgen olmayan bir seçim (L ya da çapraz) büyütülmez; eksik boşluklar yazılır. Zaten tek kapak olan seçim
  birleştirilmez. Birleşen ya da bölünen kapak dolabın ayarlarıyla başlar (eski menteşe kenarı vb. taşınmaz).
- Bir kapak bir çekmecenin önünü kapatırsa (ya da kapaklı bir boşluğa çekmece konursa) form, çekmecenin kapağın
  arkasında iç çekmece olarak kalacağını söyler: geride, kulpsuz, ön yüzü açıklığın içinde. Kendi klapası olacak
  çekmecenin boşluğunu kapağa katmayın.

**CNC kapak deseni** (resimli karolar): **Düz**, **Shaker** (70 mm kenarın içinde 4 mm derin cep), **Derzler** (100
mm arayla dikey kanallar) ya da **Kulp oyuğu** (üst kenarın arkasında oyma; kulp gerekmez). Desen 3B modele, delik
planına ve CNC dosyalarına işlenir. Kapak malzemesi MDF değilse uyarı verir.

**Yukarı açılır kapak**: tek kapaklı, ara dikmesiz dolapta **Açılış yönü ▸ Üstte** (Yukarı açılır) karosunu seçin.
Kapağın ağırlığına ve boyuna göre gazlı piston (50–200 N; 600 mm'den geniş kapakta iki piston) seçilir. 700 mm'den yüksek ya da çok ağır
kapakta katlanır klapa önerilir.

**Menteşe tipi kendiliğinden seçilir**, her kapağın oturuşuna göre: gövde kenarının üstündeki kapak (tam bindirme,
tek modül) **düz**, yanındaki kapakla aynı bölmeyi ya da rafı paylaşan kapak ve yarım bindirmeli dolap **yarım deve**,
boşluğun içindeki (içerlek) kapak **süper deve** alır. Menteşeler başlığının altında "Kapaklara göre menteşe: 2 × düz,
1 × yarım deve" gibi yazar. Bir kapağa tıklayınca **Bu parça** sayfasında resmiyle "Menteşe: yarım deve" ve nedeni
("menteşelendiği levhayı yandaki kapakla paylaşıyor") görünür. Aksesuar listesi ve delik planı da aynı tipi kullanır.

**Köşe kapakları** (L köşe dolabında) iki karodur: **Kapaksız** ya da **Katlanır**. Çerçeveli kapakta **Profil
birleşimi**: **Düz** ya da **Gönye**.

**Menteşeler** (kapakların son başlığı): **Menteşe açısı** karoları (95° / 105° / 110° / 165°; her biri açılan
kapağın üstten resmi; yalnız seçili menteşe sisteminin verdiği açılar kalır), altında **Menteşenin kapak ucuna
mesafesi** (60–300 mm, varsayılan 100: ilk ve son menteşe kabı merkezinin kapağın alt ve üst ucuna uzaklığı) ve
**Menteşe sistemi** (aşağıda "Tedarikçinizin menteşe ve rayları"; bir liste olarak kaldı, çünkü menteşe tipi zaten her
kapağa göre kendiliğinden seçilir). Menteşe bir rafa denk gelirse raftan kaçar;
kaçamıyorsa burada uyarı ve **Hızlı ayar…** çıkar (yukarıda "Raf aralığı").

Vidayla takılan menteşelerde (Freeniture standardı ve Blum, Grass, Hettich, Samet'in vidalı modelleri) kabın iki
vidası için Ø2,5×10 pilot delik açılır: standart menteşede 45 mm arayla, kap merkezinden kenarın tersine 9,5 mm
içeride; üretici menteşesinde kataloğundaki düzende (ör. Samet Star 48/6). Katlanır (L köşe) menteşenin kabına da
aynı pilotlar gelir. Bunlar isteğe bağlı pilot deliklerdir (aşağıda "Delikler ve bağlantılar"). Dübelli (INSERTA,
press-in) menteşelerde Ø8 dübel delikleri eskisi gibidir. Delik notunda "Menteşe kabı vidaları: …" satırı çıkar.

### Sürgülü kapaklar

**Kapaklar ▸ Sürgülü** seçilince önce bir pencere bu dolapta neyin değişeceğini sayar: kapak ölçüleri ve kanalları,
kapak sayısı, rayın önden aldığı 80 mm ve arkada kalan derinlik (askı borusu için yetmiyorsa gereken derinlik),
kaldırılacak dış çekmeceler ve boşluklara konmuş kapaklar, artık uygulanmayan menteşe ayarları. Geçiş yalnız **Evet**'e
basınca olur.

- 2–4 kapak yanların arasında çift kanallı rayda kayar. Son kapak hep öndedir, öbürleri sırayla arka ve ön kanalda
  (2 kapak: arka, ön; 3 kapak: ön, arka, ön). Her kapağın genişliği: (iç genişlik + (kapak sayısı − 1) × bindirme) /
  kapak sayısı.
- **Ray tipi** (resimli iki karo): **Üstten askılı** (kapaklar üst raydaki makaralara asılır, altta yalnız kılavuz)
  ya da **Alttan taşıyıcılı** (kapaklar alt raydaki makaralar üstünde yürür, üstte kılavuz). Sürgülü dolaplarda en
  yaygın iki tip budur. **Ray sistemi** listesi yalnız seçilen tipin sistemlerini gösterir; listenin altında seçilen
  sistemin özeti yazar: kapak eni aralığı, en çok ağırlık, bindirme, ray derinliği, kapağın üstünde ve altında kalan
  boşluk. Başka tipte bir üretici serisi seçilirse ray tipi de ona geçer.
- Sürgülü bir kapağa tıklayınca açılan **Bu parça** sayfasında **Bu dolabın sürgü rayı**: aynı iki karo ve sistem
  listesi. Seçim dolabın bütün kapaklarını değiştirir (tek Geri Al adımı); kasa önüne takılan sistemler (Hettich
  TopLine L) henüz kurulmadığı için seçilemez.
- **Ray sistemi**: önce Freeniture'ın iki genel sistemi — alttan taşıyıcılı (tekerlekler altta, kapak başına 60 kg'a
  kadar, gardıropta yaygın) ve üstten askılı (40 kg). Bunlarda "kataloğunuzla doğrulayın" yazar. Ray gövdenin önden
  80 mm'sini (askılıda 90 mm) alır: raflar, ara dikmeler ve içerideki çekmeceler kendiliğinden bu bölgenin arkasında
  durur. Kapak boyu iç yükseklikten sistemin payı kadar kısadır.
- Listede genel sistemlerden sonra üretici serileri gelir: Häfele Slido Classic 40 IF C, Häfele HAWA-Combino 35 IF,
  Hettich SlideLine M (kasa içi, 2 ray), Samet SMT 100. Hettich TopLine L (kasa önü) gridir: henüz kurulmaz. Bir seri
  seçince kapak boyu ve genişliği o serinin belgesindeki formülle hesaplanır, bağlantı delikleri ve kapak altı kanalı
  delinir, serinin en çok kapak boyu, ağırlığı ve genişliği denetlenir. Dolap seçilen serinin bir kopyasını saklar.
  Belgede olmayan değerler genel değerle doldurulur ve özet bunu söyler; kesitten çıkarılan değerlerin notunda
  "numuneyle doğrulayın" yazar. Ürün kodları yoktur.
- **Kapakların bindirmesi** (varsayılan 30 mm), **Kulp**: gömme kulp (Ø50, yerden yaklaşık 1 m, kapağın çekildiği
  kenarda; arka kapakta bindirmenin ötesinde) ya da yok (kapağın kendi profili); iki küçük karo: **Gömme kulp**,
  **Profil**. **Yumuşak kapanma**.
- Menteşe, kulp tipi ve dış çekmece satırları sürgülüde gizlenir. Çekmeceleri raf aralarına (pencerenin **Kapak ve
  çekmeceler** sekmesinden) koyun.
- Satırların altında canlı bir özet ve uyarılar durur: kaynak belge, eksik değerler, sistemin notu. Adım başlığında
  "2 sürgülü kapak · Alttan taşıyıcılı, çift kanal" gibi yazar. **Bu parça** sayfası kapağın hangi kanalda olduğunu
  söyler.
- Uyarılar: kapak sistemin taşıyacağından ağır ya da geniş; dar ve uzun kapak (yamulur); açılan kapağın bıraktığı
  açıklıktan geçemeyecek iç çekmece ya da sepet.
- Aksesuar listesinde üst ve alt ray (iç genişliğe kesilir), taşıyıcı takımı, kılavuzlar, stoperler, yumuşak
  kapanma, gömme kulp, ray vidası, fırça fitil çıkar. Teknik resimde kapakların üstünde çift yönlü ok vardır.
- Şablon **Gardıroplar** grubunda: **Sürgülü gardırop, 2 kapak** (1800 × 2200 × 650: tam boy askı ve raflar);
  uyarısız kurulur. Eski **Sürgülü gardırop, 3 kapak** şablonu menüden çıktı (eski belgeler onu tanır); 3 kapaklı
  bir gardırop için 2 kapaklı şablondan başlayıp kapak sayısını değiştirin.

### Çekmece yükseklikleri: her çekmece ayrı

Çekmeceler **4. Kapak ve çekmeceler** adımında, **Çekmeceler** ara başlığının altındadır: önce yerleşim, sonra
**Çekmece rayları** (aşağıda), **Raf aralarına** ve **Çekmece kutusu** (çekmece tabanı vb.).

**Yerleşim** satırı çekmecelerin klapa yüksekliğini sorar. Karoların altında kısa adları yazar, uzun adı ipucundadır:
**Eşit** (Ön yüzü eşit böl), **Sabit yükseklik** ya da (iki ve daha fazla çekmecede) **Her biri ayrı** (Her çekmece
ayrı).

- **Her biri ayrı** seçilince hemen altında her çekmece için bir **Klapa yüksekliği** kutusu çıkar (üstteki
  çekmece en üstte); yanında çekmece bloğunun ölçekli resmi her değişiklikte yenilenir.
- **0 = ortak pay**: "Sabit yükseklik" düzeninde ortak çekmece yüksekliği, "Ön yüzü eşit böl" düzeninde öbürlerinin
  bıraktığı yerin eşit payı. Örnek: 620 mm'lik ön yüzde 140 / 0 / 0 → 140 / 240 / 240.
- Hepsi dolu ve toplamları ön yüzü tutmuyorsa nedeni yazılır ("bir çekmeceyi 0 bırakın"). **Eşit böl** hepsini ortak
  paya döndürür.
- Dolap yüksekliği değişince 0 bırakılan çekmeceler büyür ya da küçülür; ölçü verilenler kalır.
- Dolapta raf ya da kapak da varsa **Ortak yükseklik (0 bırakılan çekmeceler)** ve **Çekmeceler nerede** satırları da
  görünür.

Tek bir çekmeceyi **Bu parça** sayfasından da değiştirebilirsiniz (aşağıda "Bir parçayı değiştirmek"): klapa
yüksekliği, çekmece iç yüksekliği ve çekmece derinliği (ray boyu).

### Çekmece rayları

**4. Kapak ve çekmeceler** adımındaki **Çekmece rayları** başlığında önce **Ray tipi** karolarla seçilir:
**Bilyalı**, **Gizli** ya da **Metal kutu**. Karo o tipin listedeki ilk sistemini seçer (Bilyalı: Freeniture
standardı). Altındaki **Çekmece rayı sistemi** listesi (tipe göre sıralı) dolabın sistemini seçer (aşağıda
"Tedarikçinizin menteşe ve rayları"); listeden başka tipte bir sistem seçilirse karo da ona geçer. Metal kutu
seçenekleri ve ray boyu da buradadır. Bir çekmecenin **Bu parça**
sayfasından da seçilebilir (aşağıda "Bir parçayı değiştirmek"). Dolabın bütün çekmeceleri aynı raylarla çalışır.

**Metal çekmece kutusu: Samet Smartbox.** **Ray tipi**'nde **Metal kutu** (ya da *Çekmece rayı sistemi* listesinde
**Samet Smartbox**) seçilince üç satır çıkar:

- **Metal yanaklar** (küçük karolar): **Bordürsüz** (99 mm), **Tek bordürlü** (155 mm), **Çift bordürlü** (219 mm).
  Seçilen yüksekliğe yetmeyen alçak bir çekmece sığan en yüksek olanı alır. Hiçbirine yetmezse (bordürsüz için en az
  102 mm) program söyler.
- **Taşıma**: 40 kg ya da 65 kg (65 kg raylar 450 mm'den başlar; daha kısa çekmeceler 40 kg alır).
- **Renk** (renk örnekli karolar): **Beyaz** ya da **Gri** (ürün kodlarında ve 3B'de).

Metal yanaklar raylarıyla birlikte satın alınır: kesim listesine, levha planına, etiketlere ve CNC'ye girmez,
delinmez. 3B'de, teknik resimde ve patlatılmış görünümde gri kutu olarak görünür; **Bu parça** sayfası bunu söyler,
düzenleme önermez. Atölye her çekmece için yalnız **tabanı** (iç genişlik − 81 × ray boyu − 5) ve **arkalığı** (iç
genişlik − 90; 68 / 116 / 180 mm yüksek) keser; ikisinin kalınlığı **8. Malzeme ve kalınlıklar** adımındaki
**Çekmece kutusu levhası**dır (16 ya da 18 mm). İç derinlik en az ray boyu + 3 mm olmalıdır.

- Delikler (Samet kataloğu s. 290–295 ve Smartbox kılavuzu s. 4–5): gövde yanlarında ray vidaları (rayın altından
  32 mm yukarıda, ön kenardan 37 ve 69 mm ile 37 + D mm; 65 kg'da birer vida daha; en alttaki çekmecenin rayı gövde
  tabanına oturur); klapanın arkasında bağlantı delikleri (rayın altından 51,5 ve 83,5 mm, aralarında iç genişlik −
  35); bordürlü çekmecelerde bordür çubuğu delikleri Ø10×12 (147,5 ve 211,5 mm, aralarında iç genişlik − 29);
  arkalığın arka yüzünde arkalık tutucu vidaları (tabanın üstünden 19 ve 51 mm, uçlardan 9 mm).
- Aksesuar listesi: temel paket (ray + metal yanaklar + klapa bağlantı parçaları), arkalık tutucuları, bordür
  çubukları ürün kodlarıyla; 600 mm ve daha geniş çekmecelerde klapa dengeleyicisi; 3,5×16 vidalar.
- Henüz yok: kapak arkasındaki iç çekmeceler (Samet'in metal ön panelli "In-Box" modelleri; program bunu açıkça
  reddeder), metal arkalık, dengeleyici deliklerinin delinmesi, 3B'de yanak profilinin gerçek biçimi.

### Raf aralarına çekmece

Raf aralarına çekmece **Raflar, dikmeler, kapaklar ve çekmeceler** penceresinin **Kapak ve çekmeceler** sekmesinde
konur: aralığı seçip **Çekmece**'ye basın; **Çıkar** onu çıkarır (yukarıda "Raflar ve dikmeler penceresi"). Formun
**4. Kapak ve çekmeceler ▸ Raf aralarına** başlığında bu çekmecelerin **Klapaları** (**Yüzeyde**, **Gömme**) ve
**Derinlikleri (ray boyu)** seçilir. Üst üste iki aralığa çekmece konunca **Çekmecelerin arasında** satırı çıkar:

- **Sabit levha** (varsayılan): iki çekmecenin arasındaki raf artık raf değildir. Raf pimi yerine gövde gibi
  bağlanır (dolabın bağlantısıyla: minifix, konfirmat…) ve arkaya kadar tam genişlikte olur.
- **Levhasız**: o raf yapılmaz. Klapalar kaldırılan rafın yarısı kadar uzar; aralarında yalnız kapak boşluğu kalır.
  Kutular ve raylar yerlerinde kalır.

Kesim listesi, delikler ve patlatılmış görünüm buna göre değişir. Tek bir rafın desteği yine **Bu parça**
sayfasından değiştirilebilir.

Raf ya da bölme sayısını değiştirince artık sığmayan boşluk kapakları, ara çekmeceler ve iç donanım tek tek çıkarılır,
kalanlar korunur. Neyin neden çıkarıldığı adımın altında yazar.

### İç donanım: askı borusu, çekmeli sepet, pantolonluk, köşe donanımı

İç donanım da pencerenin **Kapak ve çekmeceler** sekmesinde, **Çekmeceler ve aksesuarlar** bölümünde konur: bir göz
seçip **Askı** (askı borusu), **Sepet** (çekmeli sepet) ya da **Pantolonluk**'a basın; **Çıkar** onu kaldırır. Bir
gözde tek şey olur.

- **Askı borusu**: oval 30×15 boru, üstteki levhanın 45 mm altında, kalan derinliğin ortasında, iki yan taşıyıcıyla;
  900 mm'den uzunsa üstteki levhaya bir orta taşıyıcı da gelir. Uyarılar: derinlik 520 mm'den azsa (ceket kapağa
  sürtünür), borunun altında 900 mm'den az yer varsa (gömlek ve ceket 900, palto 1400 mm ister).
- **Çekmeli sepet** ve **Pantolonluk**: bölmeye sığan katalog ölçüsü (30, 40, 45, 50, 60, 80, 90 cm dolap için;
  pantolonluk 60–100 cm) ve sığan en uzun ray seçilir. Bölmede 25 mm'den fazla boşluk kalırsa uyarı çıkar. Menteşeli
  kapağın arkasındaysa listeye ray ara parçası eklenir; 95° menteşede uyarı çıkar.
- **Köşe donanımı** (**2. Dış ölçüler** adımında, köşe dolaplarında; karolar **Raflı**, **Döner sepet**,
  **Çekmeli**): L köşede döner köşe sepeti 3/4 (kolların
  ölçüsüne göre Ø700, Ø750 ya da Ø800), kör köşede köşe çekmeli sistem (1000 mm'den geniş dolap, 450–600 mm kapak).
  Kendi tablaları olduğu için raf sayısı 0 olur.

### Baza ve ayak

**5. Baza ve ayak** adımı dolabın neyin üstünde durduğunu sorar.

![Baza ve ayak adımı, bir ayak seçili](guide/50_base_legs.png)

**Dolap neyin üstünde duruyor** dört resimli karodur (masada yalnız **Yerde** ve **Ayaklar**):

- **Yerde** (baza ya da ayak yok).
- **Baza**: yanlar yere kadar iner. Baza yüksekliği ve geri çekmesi; **Arkaya da baza koy** (arkadan içeride ne kadar
  durduğuyla); **Baza destek dikmeleri** (0–6): **Eşit aralıklı** (tek dikme ortada) ya da **Benim ölçülerimle**
  (merkezlerin soldan uzaklığı). Arka baza ve destek dikmeleri düz dolaplarda olur; dikmeler yalnız yanların
  arasındaki bazada. Kesim listesinde arka baza ve destek dikmeleri ayrı satırlardır.
- **Ayaklar**: resimli bir galeriden ayak seçersiniz. Gruplar: **Gizli ve ayarlı** (mutfak ayağı, ayarlı metal
  yuvarlak ve kare, vidalı ayar ayağı), **Pabuçlar** (plastik pabuç 4–7 mm, yanların altına), **Mobilya ayakları**
  (konik, prizma, kare), **Masif ve metal** (metal uçlu konik ve prizma), **Lüks** (topuz, tornalı, firkete, metal
  konik). Resmin üstüne gelince açıklaması çıkar. Seçilen ayağın büyük resmi ve yükseklik aralığı görünür; altında
  üstteki ve alttaki ölçü (Ø ya da □), **Ayak rengi** ve **Metal ucun rengi** (renk örnekli küçük karolar; yalnız
  seçilen ayağın renkleri). Firkete ayakta **Dal sayısı**: 2 (U
  bükümlü), 3 ya da 4 (yuvarlak ayakta birleşir). **Ayakların kenardan uzaklığını ben vereyim** iki değer sorar:
  **Ayakların yanlardan uzaklığı** ve **Ayakların önden ve arkadan uzaklığı**. Altta ayak sayısı ve yerleri yazar.
- **Baza + ayak**: gizli ayarlı ayaklar ve önlerinde dolap genişliğinde klipsli baza. Tek ayar **Baza ve ayakların
  geri çekmesi** (en çok 100 mm): ön ayaklar bazanın hemen arkasında durur, baza geri gidince ayaklar da gider; arka
  baza varsa arka ayaklar da ona göre yerleşir. Burada önden-arkadan uzaklık kutusu gösterilmez.

Aksesuar listesinde ayak adı ölçüsü ve rengiyle yazar (ör. "Masif konik ayak, metal uçlu 180 mm, Ø50/Ø30, Ceviz,
metal uç: Altın (pirinç)"); tabla vidası, M8 dübel, pabuç vidası, baza klipsi ve destek vidası da çıkar. Render ayağı
kendi renginde çizer.

Eski projelerdeki "ayar ayakları" **Ayaklar ▸ Vidalı ayar ayağı** olarak açılır. Mutfak oluştururken verilen mutfak
geneli baza yüksekliği ve tuvalin kendi baza boşluğu eskisi gibi yerindedir.

### Aksesuarlar: kulplar

**6. Aksesuarlar** adımında yalnız kulplar vardır. Menteşeler ve çekmece rayları **4. Kapak ve çekmeceler**
adımındadır (yukarıda "Kapaklar: menteşeli ya da sürgülü" ve "Çekmece rayları"). Dolabın kapağı ve çekmecesi yoksa
adım bunu söyler. Kapak sayısı 0 olup kapakları pencereden boşluklara konan dolapta da kulp ayarları görünür.

![Aksesuarlar adımı: kemer kulp, çekmecelerde kendi kulbu](guide/51_accessories.png)

**Kapak kulpları**

- **Kulp** (resimli karolar): **Çubuk**, **Düğme**, **Profil**, **Bas-aç** ya da **Gola**.
- Altında resimli bir galeri: **Çubuk kulplar (iki delik)**: Boru, Kemer, Kare, Yassı, Uzun ince, Kepçe, Ahşap;
  **Düğmeler (tek delik)**: Yuvarlak düğme, Kare düğme, Mantar, T düğme, Halka, Ahşap düğme. Resmin üstüne gelince
  açıklaması çıkar. Bir düğme resmini seçince **Kulp** kendiliğinden **Düğme** olur.
- **Delik aralığı**: modelin satıldığı ölçülerden (ör. Boru 96–320, Uzun ince 192–1216, Kepçe 64 ya da 96 mm).
- **Renk** (renk örnekli küçük karolar; metaller parlak, ahşaplar damarlı): modelin renklerinden: paslanmaz çelik,
  krom, mat siyah metal, altın (pirinç), bakır, antrasit; ahşap modellerde meşe, ceviz, doğal kayın, siyah. Uzun adlar
  kısalır (**Paslanmaz**, **Mat siyah**, **Kayın**); tam adı ipucundadır.
- **Kulp yeri** (resimli karolar): **Üstte**, **Ortada**, **Altta** ya da **Kurala göre**.

**Çekmece kulpları**

- **Klapalar**: **Kapaklarla aynı** ya da **Kendi kulbu**. Kendi kulbunda klapalar için ayrı bir galeri, delik aralığı,
  **Renk** karoları ve kulp yeri gelir.

Delikler modele göre değişmez: çubuk kulpta iki, düğmede bir Ø5 delik. 3B görünüm, render ve aksesuar listesi modeli ve
rengini gösterir (ör. "Kemer kulp · 128 mm delik aralığı · Altın (pirinç)"). Adım başlığında "Kemer kulp 128 ·
çekmeceler: Kepçe kulp" gibi bir özet yazar.

**Gola**: kulpsuz alt ve boy dolaplar için (düz dolap, bindirme kapak). Her kapak parmak payı için 30 mm aşağıda
biter; yanlarda (ve ara dikmelerde) üstte L, kapak aralarında C profil yuvası açılır; üst tabla (ya da ön kuşak) yuva
derinliği (27 mm) kadar geride durur. Aksesuar listesinde dolap genişliğinde L ve C profiller, profil kapakları ve
vidaları çıkar. Eski "Gola çekmeceli alt dolap" şablonu menüden çıktı: **Mutfak ▸ 3 çekmeceli alt dolap**'ı seçip
**Kulp**'ta **Gola**'yı seçin.

### Arkalık

**9. Arkalık** adımında arkalığın türü, levhası ve malzemesi seçilir. **Arkalık** satırı beş küçük karodur (uzun
adları ipucunda): **Çakma** (bindirme: arka kenarlara takılan arkalık), **Kanalda** (kanala geçmeli, arkadan
içeride), **Lambalı** (arkayla aynı hizada), **Kuşaklı** (arkalıksız, üstte kuşak) ya da **Arkalıksız** (kuşak da
yok).

- Çakma arkalıkta aksesuar listesinde vida yerine arkalık çivisi ya da zımbası (yaklaşık 100 mm'de bir) çıkar.
- Kanala geçmelide **Kanalın arka kenara uzaklığı** ve **Kanal derinliği** sorulur.
- Lambalıda **Lamba derinliği** sorulur. Lamba gövde levhasının kalınlığının %60'ından derin olamaz; fazlası girilirse
  uyarı verir.
- Kuşaklı (açık arkalı) dolapta **Arka kuşak yüksekliği** ayarlanabilir; 0 = arkası tamamen açık.
- **Kuşaklar bu adımdadır**: **Arka kuşak yüksekliği**, **Ön kuşak yüksekliği** ve yatakta **Başlık, yatağın üstünde**
  (eskiden **Dış ölçüler** adımındaydı). Masada ve yatakta bu adım yalnız kuşakları gösterir.
- **Arkalıksız**: dolapta ne arkalık ne arka kuşak olur. Bir nişe ya da başka bir dolaba sabitlenen dolaplar içindir.
  Buradan **Kuşaklı**'ya geçince kuşak alışılmış yüksekliğiyle (100 mm) geri gelir. Masa, bank ve yatakta bu seçenek
  yoktur; onların kuşakları gövdenin parçasıdır.

**Arkalık bölme**: büyük bir arkalık birkaç parçaya bölünebilir. Küçük karolar: **Bütün** (bölme yok), **Her … mm**
(her X mm'de bir), **Dikmelerde** (dikmelere göre), **Eşit** (eşit parçalara; **Parça sayısı** 2–10) ya da
**Ölçülerim** (adet ve ölçüleri siz girersiniz, raf düzeni gibi: `600 = =`). **Parçalar**: **Yan yana** ya da **Üst
üste** (dikmelere göre bölme hep yan yanadır).

- Parçalar kesim listesinde, etiketlerde ve 3B modelde ayrıdır: Arkalık 1/3, 2/3 … (parça numaraları 05, 052,
  053).
- Her parça payından 1 mm kısa kesilir, böylece parçalar zorlanmadan yan yana girer. Bu 1 mm parçanın kesim
  kenarından alınır (ortadaki parçada iki kesim kenarından yarımşar); dış kenarlar kanalda eskisi gibi kalır. Örnek:
  1200 mm'lik arkalık 500 mm'de bir bölünürse parçalar 499, 499 ve 199 mm olur.
- Bir kesim orta dikmenin (üst üste bölmede sabit rafın) ortasına denk gelirse parçalar dikmeye çakılır. Denk
  gelmezse kesim boyunda bir **arkalık birleştirme profili** aksesuar listesine ve maliyete girer (fiyatı
  katalogdaki `back_joint_profile_<uzunluk>` anahtarıyla). Adımın altındaki not kaç parça ve kaç profil çıktığını
  söyler.
- Paketleme sekmesi, bölününce paket küçülecek arkalıklar için bölme önerir (aşağıda "Paketleme").

### Parçaya özel ayarlar

Dolabı kurallar yapar: raf sayısı, kapak sayısı, kulp tipi. Bazen tek bir parça farklı olmalıdır: bir raf iki delik
yukarıda, bir kapak camlı, bir kapağın kulpu biraz aşağıda. Bunlara **parçaya özel ayar** denir.

1. Böyle ayarı olan bir dolabı seçin. Formun en altında (12. adımın altında) **▸ Parçaya özel ayarlar: 3** gibi,
   kaç ayar olduğunu söyleyen katlanır bir kutu durur. Başlığına tıklayınca açılır. Uygulanamayan bir ayar varsa
   kutu kendiliğinden açık gelir.
2. Her satır bir parçayı ve neyin farklı yapıldığını söyler. Delikler, kesim listesi, etiketler ve çizimler
   bu ayarlara göre yapılır.
3. Bir parçayı yine kuralın yaptığı gibi yapmak için satırdaki **Kurala dön**'e basın. Tek **Geri al** adımıdır.
4. Raf sayısını azaltırsanız kalkan rafın ayarı silinmez. Satırda "Bu parça artık yok" yazar. Rafı geri
   eklerseniz ayar yine uygulanır. İstemiyorsanız **Kaldır**'a basın.

![Parçaya özel ayarlar](guide/27_exceptions.png)

> İpucu: Olmayacak bir ayar (çekmeceye çarpan raf, arkasında yan olmayan menteşe) hiç yapılmaz; Freeniture nedenini
> söyler. Satırdaki **Bu parça** o parçanın sayfasını açar (aşağıda).

### Bir parçayı değiştirmek

Bir dolap seçiliyken panelde "Bir parçayı değiştirmek için üzerine tıklayın." yazar.

1. 3B görünümde (ya da ağaçta) bir rafa tıklayın. Panelde **Bu parça** açılır: üstte parçanın adı, altında o
   parçada neyin değişebileceği. Fare 3B görünümde değilse **Parça seç** düğmesinden de seçebilirsiniz.
2. Rafı bir delik yukarı almak için **▲ Bir delik yukarı**'ya basın. Raf 32 mm'lik pim sırasında bir delik
   yukarı çıkar; pim delikleri de onunla gider. Her basış tek **Geri al** adımıdır.
3. Bir ayar kuralın yaptığından farklıysa altında **Kural:** ile kuralın değeri ve **Kurala dön** görünür; **Kurala
   dön** o ayarı geri alır. Kuralın yaptığı gibi duran ayarların altında bir şey yazmaz.
4. Uzunluklar tek satırdadır: **▼ 10 | değer | ▲ 10 | Uygula** (düğmelerin uzun adı ipucunda). Tam ölçü isteyen
   ustalar değeri kutuya yazıp **Enter**'a ya da **Uygula**'ya basar. Pimli raf yalnız pim sırasında durur; başka
   bir yükseklik için rafı **Sabit** yapın (bağlantılı, pimsiz), sonra yüksekliği yazın.
5. **Raf taşıma** bu rafın neyin üzerinde duracağını resimli karolarla seçer: **Pimli**, **Rafix**, **Gizli** ya da
   **Sabit** (yukarıda "Raflar neyin üzerinde").

![Bu parça: bir raf](guide/29_this_part_shelf.png)

**Levha kalınlığı.** Yanlar, üst ve alt tabla, raflar, ara dikmeler ve boşlukları bölen dikme ve raflar kendi
kalınlığında olabilir: **Bu parça ▸ Parça ▸ Levha kalınlığı** (6–60 mm). Değeri yazıp **Enter**'a ya da **Uygula**'ya
basın; **▲** / **▼** 1 mm değiştirir. Birkaç levha seçiliyse (ör. iki yan) yazılan değer hepsine uygulanır. **Kurala
dön** dolabın kalınlığına döndürür.

- Levhanın dış yüzü yerinde kalır: yanın dış yüzü, üst tablanın üst yüzü, alt tabla ve rafın alt yüzü, ara dikmenin
  ortası. Ona değen levhalar o kadar kısalır ya da uzar (25 mm'lik üst tablada yanlar ve ara dikmeler 7 mm kısalır;
  kanaldaki arkalık da); dolabın dış ölçüsü değişmez.
- Delikler levhanın gerçek kalınlığına göredir: raf pimi derinliği, arkalık kanalı, sürgülü kapak rayının vidaları.
  İnce levhada bağlantı uyarıları çıkar (ör. 12 mm'lik yanda Minifix).
- Olmadığı yerlerde nedeniyle "Uygulanmadı" yazar: çekmece rayı taşıyan yan, kalınlaşan levhanın yerinde başka bir
  parça (ör. gömme kapak), L köşe dolap, bükülmüş kenarlı dolap, cihaz dolabı.
- Kesim listesi ve levha planı farklı kalınlıktaki levhaları ayrı levhaya koyar.

Kapağa tıklayınca sayfa kısa ve sıkıdır. Seçimler resimli karolardır (resim, altında tek kelime, uzun açıklama
ipucunda): **Açılış yönü** (**Solda**, **Sağda**, **Üstte**, **Altta**), kapağın oturuşu (**Yüzeyde**, **Gömme**),
kapak tipi (**Düz**, **Çerçeveli**, **Camlı**), **Menteşe açısı** ve çerçeveli kapakta profil birleşimi (**Düz**,
**Gönye**). Menteşe sayısı da buradadır; **Bu kapağın menteşesi** bir açılır listedir. Altında kulp, **Formniture** satırı (aşağıda "Formniture: kapak
tasarımcısı") ve **Bu kapağı koyma** gelir.

Çekmece bloğundaki bir çekmecenin klapasına tıklayınca en üstte üç uzunluk durur (her biri **▼10 · değer · ▲10 ·
Uygula**); raf arasındaki bir çekmecenin önü (**Yüzeyde**, **Gömme**) de karoyla seçilir:

- **Klapa yüksekliği**: farkı üstteki çekmece alır (en üstteki için alttaki); toplam yükseklik değişmez. Tek Geri al
  adımıdır ("Çekmece yüksekliklerini değiştir"). Bir çekmece çok alçalacaksa nedeni yazılır.
- **Çekmece iç yüksekliği**: çekmece kutusunun yan duvarlarının yüksekliği (sığ bir çekmece için alçaltılır), yalnız
  bu çekmecede. En çok klapanın izin verdiği kadar (fazlası nedeniyle reddedilir), en az 60 mm'lik kutu. Raf
  aralarındaki çekmecelerde de vardır.
- **Çekmece derinliği (ray boyu)**: yalnız bu çekmecenin kutusu ve rayları değişir; delik planı ve aksesuar listesi
  (ray boyları ayrı satırlarda) ona göre yapılır. Kural değerini seçince istisna kalkar.
- **Bu dolabın çekmece rayları**: ray boyunun altında dolabın ray sistemi buradan da seçilir. Bütün çekmeceler aynı
  raylarla çalıştığı için seçim dolabın bütün çekmecelerine uygulanır; tek **Geri al** adımıdır.

Uzunlukların altında yalnız izin verilen aralık yazar ("64 – 416 mm arası"); neden o aralık olduğu ipucundadır.

Kulba tıklayınca yalnız kulp gelir:

- **Kulbu hizala** (resimli karolar): **Üstte**, **Ortada**, **Altta** ya da **Kurala göre** (alt dolap kapağında üstte, üst
  dolapta altta, boy dolabında yerden 1 m'de). Hizalayınca kulbun kendi kaydırması sıfırlanır.
- **▲ 10 mm yukarı**, **▼ 10 mm aşağı** ve tam yer (hizalandığı yerden + yukarı, − aşağı).
- **Delik aralığı (çubuk boyu)**: çubuk kulpta **▲ 32 mm uzun** / **▼ 32 mm kısa** ya da tam değer (32'nin katı).
  Çubuk her uçta 12 mm daha uzundur; 3B'de ve aksesuar listesinde kulp yeni boyuyla çıkar.
- İnce ayar: **Açılan kenardan uzaklık** (kurala göre 40 mm; klapada serbest kenardan) ve **Üst ya da alt kenardan
  uzaklık** (üstte ya da altta duran kulbun en yakın deliği, kurala göre 60 mm).
- **Bu kulbu kaldır**.
- **Bu dolabın bütün kulpları**: aynı **Üstte / Ortada / Altta / Kurala göre** karoları ve **10 mm aşağı / yukarı**,
  dolabın bütün kulplarına birden (tek Geri Al adımı). Hizalama dolabın **Kulp yeri** ayarını değiştirir ve kulpların
  kendi hizalarını ve kaydırmalarını kaldırır.

Dolabın kendi formunda (**6. Aksesuarlar**) da **Kulp yeri**: **Üstte**, **Ortada**, **Altta**, **Kurala göre**; **✓ Değişiklikleri uygula** ile bütün dolaba uygulanır. Klapaların kendi kulbu varsa onların kulp yeri
ayrıdır.

Tam değer kutuları sınır dışındaki bir değeri sessizce eski haline döndürmez; "… verilemez: … arasında olur" der.
Kutunun altında izin verilen aralık yazar; açıklaması ipucundadır. Çerçeveli kapağın **Profil eni** kutusunda bu
aralık şöyle hesaplanır:
- **En az:** menteşe kabı tabla kanalına değmeyecek kadar. 110° menteşede bu 53 mm'dir (kap kenarı + kap yarıçapı +
  3 mm et + 10 mm kanal). Kanal ve 20 mm görünen profil için hiçbir profil 30 mm'den dar olamaz.
- **En çok:** kapağın dar kenarından 50 mm'lik en küçük orta tablayı çıkarıp kalanı ikiye bölersiniz. 397 mm genişliğindeki
  kapakta (397 − 50) / 2 = 173 mm olur. "Dar kenar − 10 mm" olamaz, çünkü iki yanda iki profil vardır.

Her levhada malzeme, kenar bandı ve desen yönü değişir; desen yönü karolarla seçilir: **Boyuna**, **Enine**,
**Desensiz**. Malzemenin yanındaki **…** malzeme seçiciyi açar (aşağıda "Levha stoku ve malzemeler").

- **Menteşe sayısı** kapak yüksekliğine (klapada genişliğine) göre gelir; burada değiştirilebilir ama en çok
  önerilen sayının iki fazlası kadar ve menteşeler arası 250 mm'den az olmayacak kadar: 500 mm'lik kapak 2, 1200 mm'lik
  5, 1720 mm'lik 6 menteşe alır. Fazlası nedeniyle reddedilir; bir üretim kuralı fazlasını isterse kapak alabileceği
  kadar menteşe alır ve uyarı yazılır.
- **Boşluklara konan kapaklar** (kapak sayısı 0 iken, **Raflar, dikmeler, kapaklar ve çekmeceler** penceresinde):
  birleştirdiğiniz bir kapağı seçip **Çift kanat**'a basın — ortada buluşan, dış kenarlarından menteşeli iki kapak
  olur (sol kanat sola, sağ kanat sağa); **Tek kanat** onu yeniden tek yapar. **Bu kapak** (yüzeyde / gömme) iki
  kanada birlikte uygulanır.

- **Kapağın menteşesi**: **Menteşe açısı** (95° / 105° / 110° / 165°, menteşe sisteminin verdiği açılar; köşede ya da
  çok açılması gereken kapakta 165°) ve
  **Bu kapağın menteşesi** (**Freeniture standardı (üreticisiz)** ya da kütüphanedeki bir üretici serisi) yalnız bu
  kapak içindir.
  Delikler, aksesuar listesi (ayrı satırda) ve uyarılar bu kapağa göre yapılır; seçilen seride olmayan bir açı
  nedeni söylenerek geri çevrilir.
- **Bu levhanın bağlantısı** (gövde levhalarında: alt, üst, raf, dikme, baza…, **İşlemler** grubunda): yalnız bu
  levhanın birleşimleri için **Minifix + kavela**, **Konfirmat vida**, **Kavela + tutkal**, **Cep vidası** ya da
  **Açılı çektirme** ya da **Kendi bağlantı elemanım**. Öbür levhalar dolabın bağlantısında kalır (7. adım).
- **Bağlantılar ve delikler** grubu: parçanın bağlantıları (tür × adet, hangi parçayla) ve öbür delikleri; bu
  levhanın bağlantı türü ve deliklerin öbür yüze alınması da burada. Delikler 3B modele işlendiyse bir deliğe
  tıklayınca sayfanın üstünde ne deliği olduğu, çapı, derinliği, yüzü ve birleşimi yazar.
- **⇅ Delikleri diğer yüze del** (minifix yuvası ya da cep vidası deliği olan levhalarda: alt, üst, sabit raf, ara
  dikme, baza, kuşak…, **İşlemler** grubunda): o levhanın minifix yuvaları ya da cep vidası delikleri öbür geniş
  yüzüne geçer; örneğin levha alttan görünüyorsa ya da makine o yüzden deliyorsa. Karşı levhadaki cıvata ve vida
  delikleri ve kavelalar yerinde kalır. Açılı çektirmeyi de levhanın öbür yüzüne alır (orada karşı levha yoksa
  uyarır). Yeniden basınca kurala döner; tek **Geri al** adımıdır. Kavela ve konfirmatta görünmez: kavela kenara,
  konfirmat yanın dışından delinir. Bağlı parçada yuva zaten levhanın iyi yüzünün tersine açılır; orada iyi yüzü
  değiştirmek yuvayı da çevirir.
- **Kural deliğini değiştirmek**: 3B modele işlenmiş bir kural deliğine (raf pimi, minifix …) tıklayınca sayfanın
  üstünde **delik kartı** açılır: ne olduğu, ölçüsü, yüzü ve bağlantısı; altında **Çap**, **Derinlik** ve iki konum
  ("… kenardan": delik planındaki gibi yüzün sol ve alt kenarından); **✓ Uygula**, **✕ Bu deliği kaldır**,
  değiştirilmişse **↺ Kurala dön** ve **Kapat**. Değerleri yazarken delik 3B'de önizlenir. Değişiklik bir parçaya
  özel ayardır: yeniden kurulumda kalır, listelenir, işaretlenir; tek **Geri al** adımıdır. Başka bir delikle
  çakışan ya da levhadan taşan değişiklik reddedilir. Bağlantının öbür parçadaki eşi değişmez (kart bunu söyler).
  Dolap öyle değişir ki delik artık açılmazsa değişiklik "uygulanmadı" olarak bekler. **Bağlantılar ve delikler**
  grubunda "✎ 2 kural deliği değiştirildi · Kurala dön" gibi bir satır çıkar.
- **Gruplar açılır kapanır**: başlığa tıklayın. **İşlemler: kanal, lamba, delik, kenar profili**, **Biçim: köşeler,
  kenarlar, kendi dış hattı** ve **Levha** (malzeme, kenar bandı, desen) kapalı başlar; başlıkta kaç ayarın
  değiştiği yazar. Seçiminiz panel açık kaldıkça korunur.
- **Parçanın adı**: üstteki **Parça adı** kutusuna yeni adı yazıp **Yeniden adlandır**'a (ya da Enter'a) basın.
  Kesim listesi, etiketler, çizimler ve model ağacı bu adı gösterir; **Kurala dön** eski adı geri getirir.
  **☆** adı kendi parça adlarınıza kaydeder (ör. "Orta dikme"); sonra her parçada kutunun listesinden seçersiniz.
  Listedeki bir ad için **☆**'a yeniden basmak onu listeden çıkarır.
- **Kenar bandı**: **Levha** grubunda bantlı kenarlar yazar; **Kenar bantları…** düğmesi kenar bandı penceresini bu
  parça seçili olarak açar (renk, kalınlık, fiyat ve kenarlar orada seçilir).

![Bu parça: bir kapak](guide/30_this_part_door.png)

- **Birkaç parça birden**: **Ctrl**'ye basılı tutup birkaç rafa tıklayın. Başlıkta "3 raf" yazar; **▲** üçünü de
  bir delik yukarı alır, yine tek **Geri al** adımıdır. Farklı türde parçalarda (bir raf ve bir yan) yalnız ortak
  ayarlar (malzeme, bant, desen) gösterilir. **Parça seç** menüsünde **Bütün raflar** da vardır.
- **Değişen parçalar tanınır**: 3B'de turuncu kenar çizgisi alır (rengi değişmez; **✎ 3B'de işaretle** ile
  kapatılır), ağaçta adının sonunda ✎ olur, kesim listesinde ve üretim raporunda ✎ sütununda işaretlidir,
  çizimlerde turuncu bir işaret ve açıklaması vardır.
- **← Dolaba dön** dolabın adımlarına geri götürür. Dolabın kendisine tıklamak da aynısını yapar.
- **Hız**: **Bu parça** sayfaları ve parça değişiklikleri (proje analizi ve levha yerleşimi de) eskisinin yaklaşık iki
  katı hızlıdır; aynı parçaya ikinci tıklama anında açılır. Sonuçlar birebir aynıdır.

![Çizimde değişen raflar](guide/32_marks_drawing.png)

**FreeCAD'de yaptığınız değişiklik**: Bir rafı FreeCAD'in kendi **Yerleşim** penceresiyle taşırsanız ya da bir
levhanın malzemesini özellikler penceresinde değiştirirseniz, panelde **FreeCAD'in kendisinde değiştirildi**
kutusu çıkar ve "Bu, parçaya özel ayar olarak kalsın mı?" diye sorar. Önerilen düğmeye basın (örneğin
**En yakın pim deliğine koy**): değişiklik parçaya özel ayar olur ve kalır. **Kurala göre geri koy** parçayı kuralın
yerine koyar. Freeniture'ın saklayamayacağı bir değişiklik (bir levhanın boyu, yana kaydırılan bir yan) için
nedenini söyler; bir sonraki kurulum kuralı geri getirir.

![FreeCAD'de taşınan raf](guide/31_native_edit.png)

### İşlemler: kanal, lamba, delik, kenar profili

**Bu parça** sayfasındaki **İşlemler: kanal, lamba, delik, kenar profili** grubu parçaya kendi işlemlerini ekler.

- İşlem türü **resimli düğmelerle** seçilir (iki sırada altı düğme): **Kanal**, **Lamba**, **Delik**, **Pah** (45°,
  ölçüsüyle), **Radius** (yuvarlatma, yarıçapıyla) ve **Oluk** (içbükey çeyrek daire, yarıçapıyla).
- Pah, radius ve oluk geniş yüzlerden birinde (A ya da B) seçilen kenarın **tamamı boyunca** açılır; başlangıç ve
  uzunluk sorulmaz. Bir köşede tek profil (ya da lamba) olur; aynı kenarın iki yüzündeki profiller birlikte
  kalınlıktan en az 1 mm az olmalıdır. Bir deliğe (kenardaki minifix cıvatası, kavela) değen profil nedeniyle
  reddedilir.
- Formun üstünde seçilen işlemin **kesit resmi** durur ve her değer değişikliğinde yenilenir: levhanın kenara yakın
  kesiti, B yüzü üstte, A altta, ölçüler altta yazılı (uzak bir kanalda mesafe "≈" ile kısaltılır). Değerler − / +
  düğmeli kutulara girilir.
- Formdaki her değişiklik 3B görünümde parçanın üzerinde **turuncu, yarı saydam** gösterilir (işlemin levhadan
  alacağı hacim). Belgeye bir şey eklenmez, Geri al adımı yoktur; sayfa yenilenince önizleme kalkar.
- **Tıklanan yer kendiliğinden seçilir**: parçanın boş bir yerine tıklayınca form tıklanan yüzü ve ona en yakın
  kenarı alır; kenarın kendisine tıklarsanız o kenarı ve noktaya yakın geniş yüzü. Formun üstünde "📍 Tıkladığınız
  yer: Sağ yüz (iç), Arka kenar" gibi yazar. Delikte konum da tıklanan noktadan dolar (kenara tıklandıysa delik
  kenara açılır); kanal tıklanan noktaya ortalanır. Sonradan türü değiştirseniz de seçilen yer korunur. İşlemler
  grubu açıksa 3B önizleme de oraya çizilir. Bir işlemi değiştirirken tıklamak formu bozmaz.
- Parçanın işlem listesinde her satırın başında küçük bir kesit resmi, sonunda **✎** (değiştir), **⧉** (kopyala) ve
  **✕** (kaldır) vardır. **✎** işlemi forma yükler: düğme **✓ Değişikliği uygula** olur, yanında **✕ Kaldır** ve
  **Vazgeç**.
- **3B görünümde tıklayıp düzenlemek**: parçanın kendi kanalına, lambasına, deliğine, pahına, radiusuna ya da
  oluğuna tıklamak **Bu parça**'yı açar, İşlemler grubunu açar ve o işlemi değiştirmeye hazır getirir.
- **Başka parçaya kopyalamak**: **⧉** ile (birden çok işlem varsa altta **⧉ Hepsini kopyala**) kopyalanan işlem,
  açtığınız her parçanın İşlemler grubunda turuncu kesikli bir satırda bekler ("📋 Sol Yan parçasından
  kopyalandı: Pah 3 mm — …"), yanında **Yapıştır** ve **✕** (bırak). Ctrl+tıklamayla birkaç parça seçiliyse düğme
  **3 parçaya yapıştır** gibi olur; tek Geri al adımıdır. Aynı işlem ikinci kez eklenmez; sığmayan ya da bir deliğe
  değen işlem nedeniyle reddedilir.
- Yapıştırılan parçada **anlam korunur**: ön kenar yine ön kenar, dış yüz yine dış yüzdür (sol yanın dış yüzündeki
  pah sağ yana kendi dış yüzüne, B'ye gelir; üst tablada dış yüz üst yüzdür). Anlamı olmayan parçada (raf) yön, o da
  yoksa (kapakta "ön kenar" yok) A/B ve L1/L2/S1/S2 kodu aynen kalır.

Kenar profilleri her yere yansır:

- Profilli kenara bant çekilmez (kesim listesi, bant listesi, etiketler, CNC bant payları ve maliyet buna göre);
  parçanın öbür bantları kalır.
- Kesim listesinde **Kenar profilleri** sütunu (ör. "Pah 3 (L1·A); Oluk R6 (L2·B)").
- Delik planı PDF'inde profil yüzde turuncu kesikli şerit ve freze adıyla tablo satırı ("45° pah frezesi, 3 mm");
  teknik çizim PDF'inde parça görünüşlerinde turuncu çizgi (uçtan bakışta profilin kendi eğrisi) ve not.
- CNC DXF'te katman `EDGE_CHAMFER_3` / `EDGE_ROUNDOVER_6` / `EDGE_COVE_8` (profilin yüzde kapladığı şerit). G-kodu,
  makinenin bıçak kütüphanesinde uygun pah (90°), yuvarlatma ya da oluk bıçağı varsa profili kendisi işler (bıçak
  kenarın dışında, pilot yarıçapı kadar açıkta; standart profildeki V90 45° pahları işler). Yoksa ve woodWOP MPR'de
  profil işlenmez; programın başında "profil frezesiyle işleyin" uyarısı yazar (aşağıda "Bıçak Yöneticisi").
- İşçilikte "N kenar profili, m" kalemi; proje JSON'unda `profiles`.

### Biçim: köşeler, kenarlar, kendi dış hattı

**Bu parça** sayfasındaki **Biçim: köşeler, kenarlar, kendi dış hattı** grubu parçayı dikdörtgenden başka bir biçimde
kestirir. Parçanın resmi dolaptaki duruşuyla çizilir (dikme ve kapak dik, raf yatık): kesildiği dikdörtgen kesikli,
biçimi dolu; kenar adları S1/S2 (kısa) ve L1/L2 (uzun).

- Hazır biçimler: **Yuvarlatılmış köşe** (yarıçap), **Pahlı köşe** (boy ve en yönünde), **Çentikli köşe**
  (süpürgelik, boru için: boy × en), **Kemerli kenar** (uçları aşağıda, ortası tam: kemerli kapak) ve **Oyuk kenar**
  (ortası içeri: baza hattı). Köşe ve kenar dolabın diliyle seçilir (Alt kenar · Arka kenar); uygulanmadan önce
  resimde görünür; sığmayan biçim nedeniyle söylenir. Kemerli ve oyuk kenarın iki köşesi dik kalır.
- Her biçimin yanında **✕** vardır; **Dikdörtgene dön** hepsini kaldırır.
- **✏ Sketcher'da çiz**: parçanın şimdiki dış hattı yüzeyine bir FreeCAD Sketcher çizimi olarak konur ve açılır
  (kesildiği dikdörtgen yardımcı çizgidir). Çizgi, yay ya da eğri (B-spline da olur) çizin, Sketcher'ı kapatın ve
  **Çizimi al**'a basın: en büyük kapalı hat parçanın biçimi olur (tek Geri al adımı), çizim kaldırılır. Yaylar yay
  olarak kalır, öbür eğriler 0,05 mm'lik adımlarla alınır.
- Biçim bir deliği (minifix, kavela, pim, menteşe kabı) kesip atacaksa reddedilir, nedeniyle. Dolap küçülüp biçim
  sığmazsa biçim saklanır ama uygulanmaz (parçaya özel ayarlar listesinde ⚠).
- Nereye yansır: 3B model (gerçek yaylarla); kesim listesi (dikdörtgen ölçü kalır, **Biçim** sütununda "çentik
  100×60 (S1·L2)" gibi); CNC yüz programları ve DXF (dış hat frezeyle, bantlı kenarda bant payı düşülür; frezeden
  dar iç köşe ya da oyuk reddedilir); levha programında "biçimli parça: dikdörtgen kesilir, kendi dış hat programıyla
  kes" notu; teknik çizim, teknik resim paftaları, patlatılmış görünüm ve kesitler.
- Bilinenler: eğri kenarın bandı dikdörtgen kenarı kadar sayılır; woodWOP programı dış hattı kesmez (dikdörtgen);
  parçanın ortasındaki boşluklar Sketcher'dan alınmaz, onlar için **İşlemler ▸ Delik** kullanılır.

### Kavisli kenarlar: dolabın kenarını bükmek

Bir dolabın kenarı yuvarlatılabilir: dikme ile tabla birleşmez, tek bir levha kanallarla bükülür (kanallı büküm).

**Kavisli kenarlar…** düğmesi **Tasarım** araç çubuğunda (Sil'in yanında, turuncu kavis simgesi) ve **Freeniture ▸
Tasarım** menüsündedir; seçili dolabın küp penceresini açar. Dikme, üst ya da alt tabla için **Bu parça ▸ Kavis**
grubunda da **Kenarları küp üzerinde bük…** vardır.

- Pencerede dolabın ölçülerinde bir küp durur; sürükleyerek döner. 12 kenarın birine tıklayınca yanında o kenarın
  ayarları açılır. Bükülmüş kenarlar küpte yuvarlak ve turuncu, seçili kenar mavidir.
- Kenar ayarları: **Bu kenarı bük**, **Yarıçap** (dış), **Bükülen levha** (dikmenin üst ya da alt kenarında dikme
  tablaya ya da tabla dikmeye kıvrılır), **Kavisten sonra**: kavis bitiminde biter, ölçüyle uzar (**Uzama**) ya da
  karşı levhaya kadar uzar (yalnız dikmenin üst ya da alt kenarında: dikme üst ya da alt tablanın yerini alır);
  **Uzantının levhaya birleşimi** (kavela ya da yalnız tutkal), **Destek kavisi** (kavisin altına yapıştırılan çeyrek
  daireler, adet), **İç kaplama** (kanalları gizleyen esnek levha, mm). Altında kanal sayısı ve düz levhanın ne kadar
  uzadığı yazar. Dolabın kabul etmediği bir seçimde nedeni yazılır ve **Tamam** kapanır.
- **Bütün kavisleri kaldır**. **Büküm ayarları…**: **Bıçak çapı** (6 mm), kanal aralığı (eksenden eksene, 10 mm),
  **Kabuk payı** (2 mm), en dar yarıçap (18 mm levhada 28 mm); **Yeni kavislerde de bunları kullan**. **Tamam** tek
  Geri al adımıdır.
- Kendiliğinden uyanlar: bükülen levhanın düz kısmı kavisin bittiği yerden başlar. Kavisin düzlemindeki levhalar
  (dikey kenarda tablalar ve raflar, üst kenarda arkalık) köşede kavise göre kesilir; uzantı boyunca uzanan levhalar
  (baza, kayıt, kısalan üst tabla ya da dikme) kavisin yanında biter. Üst ya da alt ön kenarın kavisine giren raflar
  kavisin arkasına çekilir, raf pimleri de onlarla kayar. Kapaklar dikey ön kenarda kavisten sonra başlar, üst/alt ön
  kenarda kavisin altında (üstünde) biter, üst/alt yan kenarda köşesi kavisle birlikte yuvarlanır. Kapak bükülen
  dikmenin öbür yanına menteşelenir; iki yan da bükülmüşse (kemer) menteşeler kavisten uzaklaşacak kadar kapak
  uçlarından içeri alınır. Uzantının ucu karşı levhaya kavelayla bağlanır.
- Olmayanlar (nedeniyle reddedilir): bir köşede buluşan iki kavisli kenar; çekmeceli ön; dikey ön kenarın yanında iki
  kapak; ara bölme yokken iki ön kenar; kanallı ya da lambalı arkalıkla arka kenar; tezgâhlı, taşan ya da kayıtlı üst
  tablada üst kenar; Gola profilinde üst ön kenar; yukarı açılan klapada üst kenar; dikmeler bazanın arasında alt
  tablanın altına iniyorsa alt yan kenar; bazanın üstünde alt ön kenar; çerçeveli kapakla üst/alt yan kenar; köşe
  dolabı, boşluk, cihaz nişi, sürgülü kapak, masa, yatak; kavisin yanında dolgu ya da yan kapama.
- Çıktılar: kesim listesinde bükülen levha düz açınım ölçüsüyle ve "üst kavis: 23 kanal …" notuyla; iç kaplama esnek
  levha şeridi, destek kavisleri çeyrek daire biçimli levha olarak. CNC yüz programı ve DXF iç yüzdeki kanalları ve
  uzantıdaki delikleri içerir. 3B'de levha, kanallı kavis ve uzantı tek parçadır. Teknik çizim (görünüşler kavisi
  yayıyla çizer, yan kesit keser), teknik resim paftaları, patlatılmış görünüm (yay, uzantı, kavise göre kesilmiş
  levhalar, iç kaplama ve destek kavisleri) ve delik planı (büyük yüzler düz açınımıyla; delikler açınımdaki
  yerlerinde, iç yüzde kanallar taranmış şeritler) kavisi gösterir.
- Bilinenler: kavisli levhanın ön kenar bandı uzantının ucundadır; bir köşede üç yöne birden kıvrılma (küre köşe)
  yoktur.

### Formniture: kapak tasarımcısı

**Formniture**, Freeniture ile birlikte gelen ikinci bir tezgâhtır (tezgâh listesinde ayrı görünür). Kapakların ve
çekmece klapalarının işlemesini tasarlar.

- **Tasarım**: çerçeve (yanlar, üst, alt), tasarım hattının **Üst** ve **Alt** biçimi (karolar: **Düz**, **Kemer**,
  **Katedral**; yükselti, omuz), köşe radyüsü ve **Ön kenarlar** (karolar: **Yok**, **Pah**, **Radius**, **Oluk**;
  altında **Profil ölçüsü**).
- **Dar kapakta kemer yarım daireye iner**: kemer ya da katedral dar bir kapağa sığmıyorsa tasarım reddedilmez;
  kemer panelin yarısı kadar alçaltılır (yarım daire) ve Formniture panelinin durum satırı ne kadar indirildiğini yazar
  ("Üstteki kemer … mm'den … mm'ye indirildi"; örneğin 600 mm'lik iki kapaklı dolabın 297 mm'lik kapağında).
- **Bıçak geçişleri**: **+ Hat** (bıçak hat boyunca gider: V kanal, boncuk), **+ Göbek** (hattın içi indirilir),
  **+ Derz** (yan yana düz derzler, aralık ya da adetle; **Kapak kenarlarından taşsın** lambri yapar), **+ Cam yeri**
  (hattın içi boydan boya kesilir; arkada pervaz için arka yüzde göbek) ve **+ Kendi desenim**. Her geçişte bıçak (E6 düz freze,
  B12 küre uç, V90 V-bıçak; V90x25 = 25 mm çaplı), derinlik, tasarım hattından uzaklık (+ içe, − dışa) ve yüz (ön ya
  da arka) seçilir; V-bıçakla hatta **Köşeleri keskinleştir** vardır.
- Tasarımda derz geçişi varsa geçiş listesinin üstünde **Derz aralığı** kutusu durur (bütün derz geçişlerine birden).
  Derzlerin yönü de karoyla seçilir: **Dikey** ya da **Enine**.
- Hat geçişinde **Tekrarla** ve **Adım**: hat o kadar kez, o kadar mm arayla tekrarlanır (+ içe, − dışa; **İçe ve
  dışa** ile iki yana). Kapağa sığmayan kopyalar atlanır ve durum satırında söylenir; derz genişliğinden dar adım
  nedeniyle reddedilir.
- Bir geçişin kesimi kapağın kenarından taşarsa tasarım reddedilmez; durum satırı bunu söyler ("… geçiş: kesimi
  kapağın kenarından taşıyor").
- **Kendi desenim**: kendi çiziminizi bıçak izler. **DXF'ten…** (milimetre çizim: çizgi, yay, daire, çoklu çizgi) ya
  da **Seçili eskizden** (FreeCAD Sketcher'da çizip eskizi seçerek) alınır; adı sorulur ve veri klasöründe saklanır
  (**✕** ile silinir). Yerleşim karolarla: **Boyut** **Sığdır** (oran korunur), **Uzat** (paneli doldurur) ya da
  **Kendi ölçüsü**; kenar payı; **Adet** ve **Boşluk**; **Kopyalar** **Alt alta** ya da **Yan yana**. Panelin biçiminden taşan desen nedeniyle söylenir. Desen
  kapağa uygulanınca FreeCAD belgesine de kaydedilir: belge başka bilgisayarda da açılır.
- **Katalog**: Shaker, V Shaker, Kemerli, Katedral, Çift hat, Boncuk, Derzli, Çerçeveli derz, Cam yeri. Değiştirilen
  tasarım katalog adını taşımaz ("Kendi tasarımı"); **Tasarımım olarak sakla…** atölyenin kendi kataloğuna ekler.
- **Makinedeki bıçaklar** ("Bıçak geçişleri"nin altında): her bıçak için ✓ (örneğin T7 V-bıçak 90°) ya da ⚠
  makinenin takım tablosunda yok. **Eksik bıçakları makineye ekle** onları başlangıç değerleriyle ekler; devir ve
  ilerlemeyi makine profilinde kontrol edin. Paso bıçağı listesinde önce makinedeki bıçaklar ("V90 — T7 …"), sonra
  profil bıçakları adlarıyla gelir; pasonun bıçağı derinliğiyle önizlenir. Profil bıçağı tasarıma adıyla girer, 3B
  modelde ve CNC'de kendi kesitiyle işler; kütüphanede olmayan bir ad tasarımı durdurur ve nedenini yazar (aşağıda
  "Bıçak Yöneticisi").

**Freeniture'dan Formniture'a ve geri.** Freeniture'da bir kapağa ya da çekmece klapasına tıklayınca **Bu parça**'nın
kapak grubunda **Formniture** satırı vardır:

1. **Formniture'da tasarla** (tasarımı olan kapakta **Formniture'da düzenle**) Formniture'ı o kapakta açar. Tasarım
   3B görünümde kapağın yerinde canlı görünür; belgeye bir şey eklenmez.
2. **Bu kapağa uygula** ya da **Dolabın bütün kapak ve klapalarına uygula** tek Geri al adımıyla Freeniture'a döner.
   **Freeniture'a dön** hiçbir şeyi değiştirmez.
3. Tasarımı kaldırmak için **Bu parça**'da **Formniture tasarımını kaldır**.

- L köşe dolabının ikinci (yandaki) kapağı da tasarım alır; **Formniture'da düzenle** o kapakta da açılır.
- Tasarım kapağa sığmazsa (çerçeve göbek bırakmıyor, dolap daraldı) saklanır ama işlenmez; nedeni yazılır. Dar
  kapağa sığmayan kemer ve katedral bunun dışındadır: yarım daireye iner (yukarıda).
- Menteşe kabı ya da kulp deliği tasarımın kesimine en az 3 mm bırakmalıdır, yoksa reddedilir. Suntalam kapakta "MDF
  ister" uyarısı çıkar. Tasarımın kenar profili olan kenara PVC bant yapıştırılmaz.
- Kesim listesinde "Formniture: Katedral" gibi yazar. Delik planı PDF'i, delik görünümü ve teknik çizimin parça
  sayfası tasarımı mor çizgilerle gösterir; dolabın önden görünüşünde kapakların üzerinde tasarım çizgileri görünür.
- **Serbest kapak**: Formniture'da dolaba bağlı olmayan bir kapak da yapılır: ölçüsünü girip **Kapağı belgeye
  ekle**'ye basın. Seçip **Seçili kapağı düzenle** ile yeniden açarsınız.

**CNC'de.** Her kapağın tasarımlı yüzü için kendi G-kodu yazılır (yaylar G2/G3; keskin köşeli V çizgilerinde bıçak son
pasoda köşeden kaldırılır; cam yeri boydan kesilir: içteki parçayı tutun). DXF'te her paso kendi katmanındadır
(`DESIGN_V90_Z5`, `DESIGN_FLOOR_E12_Z5`; gerçek yaylarla), bir de SVG önizleme çıkar. woodWOP MPR'de kontur
frezeleme olarak yazılır (DENEYSEL; V köşeleri orada yuvarlak kalır, uyarı verir). Levha (nesting) programları
tasarımlı kapağı yalnız keser: "kapağın kendi programıyla işleyin" notu düşer. Tasarım bıçağı biçimiyle ister (V90,
B12, E12); CNC çıktısı makinenin takım tablosundaki aynı biçimli bıçağın T numarasını yazar. Göbek ve cam yeri için
daha küçük bir düz freze de olur (tasarımın duvarını izler, göbeği halka halka boşaltır). Tabloda olmayan bıçağın
pasosu yazılmaz, uyarılarda adıyla söylenir.

### Yüzler arasında raf ya da bölme (bağlı parça)

> **Deneysel.** Bağlı parça, tuval ve masif mobilya henüz üretim için değildir; varsayılan olarak gizlidir. Açmak
> için **⚙ ▸ Gizli menüler**'de **Deneysel özellikleri göster**'i işaretleyin (aşağıda "Gizli menüler"). Bu
> bölümler ve "Kendi şablonunuz" yalnız o zaman geçerlidir.

**Bağlı parça**, ölçüsünü çevresindeki yüzlerden alan bir levhadır: dolabın iki yanı arasında bir raf, altı ile
üstü arasına dağıtılmış raflar, zeminden tavana iki duvar arasında bir bölme. En kolay yol 3B görünümde bir boşluğa
ya da yüze tıklamaktır (aşağıda "Bir boşluğa tıklayarak levha"). Bütün ayarları formdan da verebilirsiniz: bağlı
parça sayfasında **Tüm ayarları göster**'i açın.

1. **Levha mobilya**'nın altında **Bağlı parça**'yı seçin. Yeni parça ilk dolabın rafı olarak başlar: altının üstünde, iki
   yanının arasında, ön kenarından arkalığına kadar.
2. Her yüz üç listeyle seçilir: nesne (**Dolap 1**, **Oda**, başka bir bağlı parça), parça (**Sol Yan**,
   **Duvar 2**, **Zemin**) ve taraf (**iç yüz**, **ön kenar**…).
3. **1. Yerleşim**: **Bir yüzde** (oturduğu yüz ve **Boşluk**; örneğin altın 300 mm üstü), **Eşit dağıt** (bir
   başlangıç ve bir bitiş yüzü ve **Adet**: aralar eşit) ya da **Tekrarla** (yüzden **Adım** adım, iki yüzün
   ortasında ya da verilen uzaklıklarda).
4. **2. A yönü** ve **3. B yönü**: bir ilk yüz, sonra **İkinci bir yüze** (levha iki yüzü de izler) ya da **Sabit
   ölçü** (yüzün dışına ya da içine).
5. **Levha modeli**'ni seçin (malzeme, kalınlık, kenar bandı, desen). Levha formun altında yazar, örneğin
   "764 × 392 × 18 mm · 4 adet · Suntalam 18 mm"; yapılamayacak olan nedeniyle kırmızı yazar.
6. **＋ Bağlı parça ekle**'ye basın. Tek **Geri al** adımıdır.

![Altı ile üstü arasına dağıtılmış dört raf](guide/37_bound_part.png)

- Dolabı genişletin (panelde ya da FreeCAD'in özellikler penceresinde **Width**): raf da onu izler.
- Parçası kalkan bir yüz (**Bu rafı koyma** ile kaldırılmış bir raf) bağlı parçayı **◌** ile işaretler: son ölçüsünü
  korur, nedeni yazılır, parça geri gelince yeniden bağlanır.
- **Tüm ayarları göster** yönlerin boşluklarını, kenar başına bantları, deseni ve iyi yüzü gösterir; boşluk yüzleri
  listesi ("Altta: …") da yalnız o zaman görünür. Döndürülmüş bir yüz (aşağıda, yüz kartında) listelerde yüzün
  kendisiyle görünür, dönüşü korunur. Levha modelindeki gibi bırakılırsa iyi yüz levhanın durduğu yerden bulunur: rafın üstü (1,5 m'nin üstünde altı), derinliğe
  dik duran levhanın önü, yoksa sol yüzü; eksantrik yuvaları öbür yüze açılır. Levha modelinin kenar bandı duvara ya
  da yana dayanmayan uzun kenara gelir.
- Levha modelinde olmayan bir kalınlık, malzemenin o kalınlıktaki levha modelini alır; malzemenin gelmediği bir
  kalınlık, var olan kalınlıklar yazılarak reddedilir.
- 3B'de ya da ağaçta bir bağlı levhaya tıklamak onu listede seçer; değiştirin ve **✓ Değişiklikleri uygula**'ya basın.
- Bağlı parça sayfasındaki seçimler de resimli karolardır: uç (**Yüze kadar**, **Sabit ölçü**), yerleşim (**Eşit
  dağıt**, **Yüze koy**, **Tekrarla**) ve düzleme göre konum (**Ötesinde**, **Ortada**, **Berisinde**). Tıklayarak
  levha koyarken levha türü (**Raf**, **Dikme**, **Ara levha**), arkalık tipi ve çekmece önü de karodur; tuvalde
  önler, işlev ve çizgi türü de öyle.

#### Bağlı parçanın birleştirmeleri

**4. Birleştirmeler** levhanın her yüzünün bağlı olduğu yüze nasıl tutturulacağını söyler; delikler iki levhaya da
açılır.

1. **Kural takımı**: *Atölye standardı* (raf raf pimine oturur, bölme eksantrikle bağlanır, arkalık kanala girer;
   duvara çıta ya da köşebent), *Her yerde eksantrik*, *Kavela ve tutkal*, *Konfirmat vida*, *Bağlantısız* ya da
   kendi takımınız.
2. **Tüm yüzler**: uyduğu her yüz için tek bir kural (örneğin kavela) ya da **Kural takımına göre**.
3. Her yüzün atölyede söylendiği gibi adlandırılmış bir satırı vardır — **sol uç (a1)**, **arka kenar (b2)**, **alt
   yüz (t1)** —; altında neye değdiği ve ne aldığı yazar: **✓** yapıldı (örneğin "✓ Raf pimi · Dolap 1 ▸ Sol Yan · 10
   delik"), **·** hiçbir şeye değmiyor, **○** kullanılmadı ve nedeni (8 mm'lik arkalık eksantrik için çok ince), **⚠**
   reddedildi. Bir yüz için kural seçmek istisna yapar (**Yukarıdaki gibi** kaldırır).
4. Çizim levhayı, kenarları birleştirmelerinin renginde ve kendi delikleriyle gösterir; **Delikler** sekmesi siz
   değiştirirken levhanın yüzlerini gösterir.
5. **✓ Değişiklikleri uygula**'ya basın (tek **Geri al** adımı). Zaten açılmış bir delikle buluşacak bir birleştirme
   (menteşe tabanı, dolabın bir pimi, bölmenin öbür yüzündeki bir cıvata) ya da yüzün alamayacağı bir kural nedeniyle
   reddedilir, hiçbir şey değişmez.

- **Gövdeyi kapatan yatay levhalar raf sayılmaz**: üstüne ve altına uzanan bir yan yoksa (alt tabla, üst tabla)
  levha kural takımının bölme birleşimini alır (Atölye standardında minifix), hiçbir zaman raf pimi almaz; delik
  planı ve aksesuar listesi buna göre yapılır. Ortadaki raflar raf pimiyle kalır.
- **Kavela (Ø×boy)** ve **Minifix**: bir yüz kavela ya da minifix alabildiği sürece **Tüm yüzler**'in altında
  görünür (minifixin yanındaki kavela da bu ölçüdedir). Dolaptaki ölçülerin aynısı: 8×30 … 10×40; Ø15 · 34 mm,
  Ø15 · 24 mm (kısa cıvata), Ø12 · 24 mm (Minifix 12, 12 mm'lik levhalar için). Delikler, levha kalınlığı denetimi,
  aksesuar listesi ve CNC dosyaları seçilen ölçüyü izler; eski parçalar 8×30 ve Minifix 15 / 34 mm olarak kalır.
- Duvar, zemin ve tavan hiçbir zaman delinmez: duvara dayanan rafa **duvar çıtası**, bölmeye **köşebent** gelir
  (aksesuar listesinde). İki çıtanın köşede buluştuğu yerde kısası 20 mm kısa kalır.
- **Kanala** giren arkalık: kenarlarına eksi bir boşluk verin (örneğin yanların, altın ve üstün içine −7 mm); kanal o
  levhalara açılır.
- **CNC router** için iki geçme bağlantı; levhalardan boydan boya kesilir, her iç köşeye bir **köşe boşaltma** (köpek
  kemiği: freze çapında bir delik, kural `cutter=6` demedikçe 8 mm) açılır ki köşeli kenar yuvaya tam otursun:
  - **Yarım geçme yuvaları**: kesişen iki levha (örneğin bir bölmenin içinden geçen **↔ İki yüz arası** bir raf) her
    biri yarıya kadar, karşı kenarlardan yuvalanır. Kuralı yuvaların açılacağı kenara verin (örneğin rafın **ön kenarı
    (b1)**); kesiştiği levha öbür kenarından yuvalanır. Yuva öbür levhanın kalınlığından 0,5 mm geniştir (daha sıkı
    geçme için `play=0.2`). İki levhada da kural aynı kenardaysa reddedilir.
  - **Geçme dil ve yuva**: kenara öbür levhanın kalınlığı kadar eksi boşluk verin (örneğin −18 mm: levha onun içinden
    geçer). Kenarda 60 mm'lik diller kalır (`tab=80`), uçlardan 50 mm, aralarında en çok 300 mm; aradaki kenar öbür
    levhanın yüzüne kadar geri kesilir, öbür levhaya her dil için boydan boya bir yuva açılır.
  - Yuva hiçbir delikle buluşmaz: buluşacak bağlantı nedeniyle reddedilir. Kesim listesi kesim ölçüsü olarak
    dikdörtgeni tutar ve yuvaları not eder; etikette "2 yuva (CNC)" yazar; levha çiziminde yuvalar kırmızı çizilir;
    CNC programları yuvaları köşe boşaltmalarından geniş olmayan bir frezeyle boydan boya açar (DXF katmanı
    `POCKET_W…`, köşe boşaltmalar boydan boya delik).
- Atölyenin kendi kural takımları: `joint_set_save` komutu ya da bir kural dosyası (`joint_set_import`/
  `joint_set_export`).

#### Eğik tavan altında: yamuk ve üçgen levhalar

Çatı katı dolabı eğimli bir tavanın altında durur; oradaki bölme bir **yamuk**, dolgu bir **üçgen** olabilir.

1. Odaya eğimini verin: **Mutfak** ▸ **Oda ve duvarlar** ▸ **Eğik tavan (çatı katı)**, sonra eğimin başladığı
   duvar, **diz duvarı** yüksekliği ve açı (örneğin 1. duvar, 1000 mm, 45°). **Odayı oluştur**'a (ya da **✓ Oda değişikliklerini uygula**'ya) basın: duvarlar eğime göre
   kesilir, eğim açık renkli bir plaka olarak görünür.
2. Bağlı parçada eğimi her yüz gibi seçin: **Oda** ▸ **Eğik tavan 1**. Diz duvarına dik bir bölme için: **Yerleşim**
   bir yan duvarın iç yüzünde, boşluğuyla; **A yönü** diz duvarından, **Sabit ölçü** (derinlik); **B yönü**
   **Zemin**'den **Eğik tavan 1**'e.
3. Levha "yamuk 1600/1000 × 600 × 18 mm" olarak (yüksek ve alçak kenar, sonra genişlik) **Levhanın biçimi** altında
   küçük bir biçim çizimiyle gösterilir.
4. Açılı bir yüze gelen her ucun bir seçimi vardır: **Yüz boyunca kes** (eğime değer), **En yakın noktada
   gönyesinde** (eğimin altında kalan bir dikdörtgen; testerede daha kolay) ya da başka bir bağlı parçayla buluştuğu
   yerde **Açıortay (gönye, iki levha)**.
5. Eğimin altında raflar: zeminle tavan arasına dağıtın, **B yönü**'ne eğimden bir **Sabit ölçü** verin: arka
   kenarları eğimin açısıyla kesilir (açılı kesim); kesim listesi verdiğiniz derinliği tutar.
6. Üçgen: bir yön **Öbür yüzlerin buluştuğu noktaya kadar** gidebilir ya da eğimin öbür yüzle buluştuğu noktayı aşan
   sabit bir ölçü alabilir.

- Odada eğimin açısını değiştirin: altındaki levhalar aynı **Geri al** adımında onu izler.
- Kesim listesi levhanın kesildiği dikdörtgeni "kesim: yamuk" notuyla verir; levha planı biçimi bu dikdörtgenin içine
  çizer; CNC dosyaları gerçek biçimi keser; etiketler onu çizer; kenar bantları gerçek kenarlar boyunca ölçülür;
  notlar açılı her kenarın uzunluğunu ve açısını verir.
- Açılı bir kenarda raf pimi ya da eksantrik kullanılmaz (sayfa nedenini söyler); duvar çıtası eğimi izler.

### Kendi şablonunuz

Bağlı parçalarla tasarladığınız bir dolap — örneğin ortasında bir bölmesi ve yanında eşit dağıtılmış üç rafı olan bir
gardırop — **kendi şablonunuz** olarak saklanıp başka bir genişlik ve yükseklikte yeniden yapılabilir: bölme ortada
kalır, raflar yeniden eşit dağılır, birleştirmeler yeniden delinir.

1. Dolabı seçin (listede ya da ona tıklayarak), sonra **Şablon olarak kaydet…** — bağlı parça sayfasındaki
   **Şablon ▾** menüsünde, araç çubuğunda, Freeniture menüsünde ya da **Şablon** menüsünün **Kendi şablonlarım** alt menüsünde.
2. **Ne saklanacak**: dolap ve bağlı parçaları, bir bağlı parça ve üzerinde durdukları ya da bütün proje. Bir **Ad**,
   bir **Kategori** (ya da kendi sözcüğünüz) ve liste için bir cümle verin.
3. **Yeniden yapılırken sorulacak değerler**: genişlik, yükseklik ve derinlik her zaman sorulur; izin verdiğiniz en
   küçük ve en büyük değeri yazın. Bağlı parçaların adetlerinden, adımlarından ya da boşluklarından sorulmasını
   istediklerinizi işaretleyin ve onlara kendi adınızı verin (örneğin *Raf sayısı*, 1–8).
4. Tablonun altındaki satırı okuyun: **✓ Aynısı yeniden yapılıyor** — Freeniture şablonu kendi ölçüleriyle yeniden yaptı
   ve her levhayı ve her birleştirmeyi tasarımınızla karşılaştırdı. **Şablonu kaydet**'e basın.

![Şablon olarak kaydet](guide/45_own_template_save.png)

5. Yeniden yapmak için **Şablon** menüsünü açın: şablonlarınız **Kendi şablonlarım** alt menüsünde, levhalarının
   resmiyle durur. Değerleri verin, nereye gideceğini seçin (sonraki boş yer, odanın bir duvarı ya da bir konum) ve
   **＋ Oluştur**'a basın. Sonuç siz yazarken gösterilir; uymayan bir değer nedeniyle reddedilir. Her şey **tek Geri
   al adımında** yapılır.

![Kendi şablonundan yeniden yapmak](guide/46_own_template_make.png)

- **Kendi şablonlarım…** (Freeniture menüsü ya da Şablon menüsündeki **Kendi şablonlarım** alt menüsü): yeniden adlandırın, kopyalayın, silin, başka
  bir atölye için **Dışa aktar…** ile bir dosya yazın ya da **İçe aktar…** ile birini alın. İçe aktarma şablonlarınızdan
  hiçbirinin yerine sormadan yazmaz.

![Kendi şablonlarım](guide/47_own_templates.png)

- Odanın duvarlarına dayanan bir tasarım (iki duvar, zemin ve tavan arasındaki bir nişte duran bölme) duvarları
  yanında götüremez: **Dışarıdaki yüzleri bir referans hacme dönüştür**'ü işaretleyin; duvarlar, zemin ve tavan nişin
  ölçüsünde bir kutunun yüzleri olur, şablon sonra verdiğiniz ölçüde bir kutuda yapılır.
- **Referans hacim (dummy block):** Bağlı parça sayfasındaki **Şablon ▾** menüsünün **Referans hacim** alt menüsü,
  mobilyanın türetileceği bir hacimle çalışır. **Referans hacim oluştur…** ölçüsünü, yerini, dikey eksendeki dönüşünü
  ve kullanımını sorar: **Dış sınır: mobilya onu doldurur** (levhalar içinde) ya da **İç boşluk: boş kalır, levhalar
  çevresinde**. **Seçili nesneyi referans hacim olarak kullan** FreeCAD'de çizdiğiniz bir kutuyu (Part ▸ Küp) alır;
  başka şekiller nedeni söylenerek reddedilir. **Referans hacme bağlı parça ekle** tıklama akışını başlatır: hacmin
  bir yüzüne tıklayın (sol, sağ, üst, alt, arka, ön). **Referans hacmi düzenle…** ile genişliği 800 mm'den 1000 mm'ye
  çıkarınca ona bağlı yanlar, üst ve alt, raflar, birleşimleri ve delikleri yeni ölçüye uyar. **Referans hacmi
  göster/gizle** onu gizler (referans olarak kalır, ağaçtan seçilir), **Bağlı parçaları göster** ona bağlı bütün
  parçaları seçer, **Referans ilişkilerini incele…** her parçanın bağlı olduğu yüzleri gösterir. Referans hacim
  kesilmez; kesim listesine, maliyete ve CNC çıktılarına girmez. Şablon olarak saklanır ve başka ölçüde yeniden
  yapılır.

![Yüz kutusu olarak saklanan niş](guide/48_own_template_box.png)

### Bir boşluğa tıklayarak levha

**Bağlı parça** seçiliyken yüzleri sizin yerinize 3B görünüm bulur.

**Fareyle önizleme.** Bağlı parça sayfası açıkken 3B'de fare neyin üzerindeyse o yüz renkli bir çerçeveyle ve adıyla
görünür; tıklayınca yapılacak levha saydam çizilir. Kutunun üstündeki satır bunu sözle söyler: "Tıklayınca buraya:
Raf — 764 × 552 × 18 mm · Suntalam 18 mm". Henüz hiçbir şey yapılmaz, Geri al adımı da yoktur. Kutunun en üstünde
şimdi ne yapılacağını söyleyen tek kalın bir satır durur.

1. Levhanın gireceği boşluğa tıklayın: açık bir dolabın arkalığına, orada gördüğünüz bir yana ya da bir rafa, bir
   duvar nişinin dibine — ya da bir kapağa (Freeniture arkasına bakar). Kutu boşluğun ölçüsünü yazar; 3B görünüm
   boşluğu kapatan yüzleri adlarıyla renkli, yapılacak levhayı saydam gösterir. Yüzlerin listesi (**Altta**,
   **Üstte**, **Solda**, **Sağda**, **Önde**, **Arkada**, her biri adı ve uzaklığıyla) yalnız **Tüm ayarları göster**
   açıkken görünür; yüz kartı (aşağıda) aynısını söyler.
2. Levhayı karolarla seçin: **Raf** (yatan), **Dikme** (öne dik duran) ya da **Ara levha** (öne paralel duran);
   **⇅** sırayla çevirir.
3. **Eşit dağıt** boşluğu **Adet** kadar levhaya eşit aralıklarla paylaştırır (tek raf ortaya oturur). İsterseniz
   **Kalınlık**'ı değiştirin.
4. Büyük **＋ Buraya raf** (ya da **＋ Buraya dikme**, **＋ Buraya ara levha**) düğmesine basın: tek **Geri al**
   adımı. Levha bundan sonra yüzlerini izler.

![Tıklanan boşluğun yüzleri](guide/38_bound_click.png)

**Nereye tıklarsanız ne olur:**

- **Referans hacmin yüzüne** tıklamak levhayı o yüze dayar, seçili levha türü ne olursa olsun: alt yüz → **Alt
  Tabla**, üst yüz → **Üst Tabla**, sol ya da sağ yüz → **Sol Yan** / **Sağ Yan**, arka yüz → **Arkalık**, ön yüz →
  **Ön levha**. Fare üzerine gelince "Tıklayınca buraya: Alt Tabla — 800 × 560 × 18 mm" gibi yazar. Hangi sırayla
  yaparsanız yapın sonraki levhalar öncekilerin yüzlerinde durur (yanlar altın üstünde ve üstün altında; alt ve üst
  yanların arasında).
- **Bir levhanın geniş yüzüne** tıklamak önündeki boşluğa yeni bir levha önerir (yanın iç yüzü → ortada bir raf);
  o levhayı açmaz. Levhayı açmak için **kenarına** tıklayın ya da onu listede veya ağaçta seçin.
- Bir levhanın yüzüne tıklamak **hiçbir zaman üstüne ikinci bir levha koymaz**: altın üst yüzüne tıklayınca raf
  boşluğun ortasına gelir. Bir yüze yapışık levha için **⌖ Yüze koy**'u açıkça seçin (**Ötesinde**, **Ortada** ya da
  **Berisinde**, bir **Boşluk**la; yüz levhaya paralel olmalı). Duvar, zemin ve referans hacim yüzleri (levha
  olmayanlar) eskisi gibi levhayı yüze koyar.
- Açık bir bağlı levhanın **kendi yüzüne** tıklamak o yüzü bağlamayı başlatır (aşağıda, **Yüz bağlamak**).
- Açık bir önü yanların ön kenarları kapatır; bir nişi duvarın yüzü.

Kutunun üstünde üç küçük düğme yan yana durur: **⌖ Yüze koy**, **↔ İki yüz arası** ve parça açıkken **⇥ Yüz bağla**.

- **↔ İki yüz arası**: birinci yüze (bir yan, bir alt tabla, bir dikme), sonra karşısındaki yüze tıklayın: aradaki
  parçalardan bağımsız, birinden öbürüne uzanan ve ölçüsünü bu iki yüzden alan bir levha önizlenir; **＋ Buraya
  raf** onu ekler (tek **Geri al** adımı). Yalnız bu ilk yapılışta levha aradaki levhaların içinden geçebilir (yarım
  geçme için). Yüzler birbirine bakmıyorsa nedeni yazılır ve başka bir yüz seçilebilir.
- **Yüz bağlamak** (**⇥ Yüz bağla**): açık bir bağlı levhanın bir yüzünü başka bir yüze bağlar. Düğmeye basmanız
  gerekmez: 3B'de levhanın bir yüzüne (örneğin rafın alt yüzü ya da ara levhanın ön kenarı), sonra bağlanacağı yüze
  tıklayın; tek **Geri al** adımıdır. Yüz beklerken fare başka bir yüzün üstüne gelince levhanın bağlanınca alacağı
  hâl gösterilir ("dayalı" ya da "hizalı"); bağlanamıyorsa yüz kırmızı olur, nedeni satırda yazar (⚠). Geniş yüz
  paralel bir yüze bağlanır: ona dayalı (raf alttaki rafın üstünde) ya da onunla aynı hizada (ön kenar dolabın önüyle
  bir). **Esc** vazgeçer.
- **Uç açılı bir yüze bağlanabilir**: levhanın bir ucu (kenarı) en çok 75° eğik bir yüze bağlanır ve ucu o yüz
  boyunca kesilir (köşe seçimi **Levhanın biçimi**'nde; yukarıda "Eğik tavan altında"). Geniş yüzü eğmek için
  **Açı** kullanılır (aşağıda). Daha eğik bir yüz "Referans yüz levhanın bu ucuna göre çok eğik (en çok 75°)…" diye
  reddedilir.

**Bu levhanın yüzleri (yüz kartı).** Önerilen ya da açık levhanın altı yüzü atölye diliyle sıralanır: **alt yüz**,
**üst yüz**, **sol uç**, **sağ uç**, **ön kenar**, **arka kenar**.

- Her satırda 3B'deki işaretin renginde bir nokta (turuncu yerleşim, mavi a, yeşil b) ve neye bağlı olduğu yazar:
  "→ Sol Yan ▸ iç yüz · dayalı", "serbest: öbür uçtan 300 mm", "levhanın kalınlığı" ya da eşit dağıtılmışsa "3 adet:
  Alt Tabla ▸ üst yüz ↔ Üst Tabla ▸ alt yüz". Altında birleşmesi yazar (ör. "✓ Raf pimi · …").
- Sağda sayısı durur (boşluk, serbest ucun ölçüsü ya da kalınlık; **Enter** uygular), **⌖** (bu yüzü başka bir yüze
  bağla) ve iki ucu da bağlı yönlerde **✕** (bu ucu serbest bırak: levha ölçüsünü korur, öbür ucundan ölçülür). Bir
  uç serbest bırakılınca yönün yüz adları yer değiştirebilir; kart her zaman yüzün kendi adını gösterir.
- **Satır seçilince** altında **Açı** ve **Birleştirme** çıkar. **Açı**: bağlı olduğu yüz o yüzün bir kenarı
  çevresinde döndürülür (öbür kenar yükselir). Örneğin alt tablanın üst yüzü ön kenarı çevresinde 15° → arkaya doğru
  yükselen ayakkabı rafı; bir yanın iç yüzü arka kenarı çevresinde 20° → açılı bölme. Levha döndürülmüş yüzü izler
  (dolap genişleyince de). Açılı yerleşen levha kendi eğik çerçevesindedir, dolabın parçası sayılmaz (bağlı parça
  sayfasında açılır). **Birleştirme**: o yüzün kendi kuralı ya da **Kural takımına göre** (4. adımdaki yüz listesinin
  aynısı).
- Açık parçada her kart işlemi tek **Geri al** adımıdır; önerilen (henüz eklenmemiş) levhada yalnız öneri değişir.
  Yapılamayan bir değişiklik "Değişmedi: …" ile reddedilir.

**Parçalar iç içe girmez.**

- Tıklamayla önerilen levha girdiği levhaların yüzünde durur (kendiliğinden sığdırılır).
- Paneldeki bir değişiklik (form, yüz kartı, hizalama düğmeleri) bir levhayı başka bir levhanın içine sokacaksa
  reddedilir, nedeni yazar ("Raf, Sol Yan levhasının içine girerdi: ⇲ Sığdır'a basın…") ve parça olduğu gibi kalır.
- **⇲ Sığdır** (levha başka birinin içindeyken görünür) girdiği her ucu o levhanın yüzüne bağlar (tek Geri al adımı);
  levha kalınlığı yönünde içindeyse nedeni söylenir.
- Kanala giren arkalık, geçme yuvaları gibi bilerek yapılan girişler iç içe sayılmaz. Duvarlar yalnız uyarı verir.
- Listede aynı adı alan yeni parçalar numaralanır (Raf, Raf 2, Raf 3); başka bir levhanın içinde duran parçanın
  önünde **⧉** işareti durur; liste altı satıra kadar uzar.
- Bir arkalık açıp sonra yeni bir levhaya tıklayınca yeni levha arkalığın 8 mm MDF'sini değil, son yapılan levhanın
  (ya da atölyenin) levha modelini alır.

**Dolaba eklenen levha dolabın parçasıdır.**

- Bir dolabın yüzlerine bağlanan raf ya da dikme eklenince panel dolaba döner ve levhanın kendi sayfasını açar: adı,
  kimliği, ölçüsü, malzemesi, birleşimleri; **Yeniden adlandır** ve **Bu parçayı sil**. Levhanın kenarına sonradan
  tıklamak da dolabı ve bu sayfayı açar. Levha dolabın kesim listesinde, etiketlerinde, teknik çiziminin ön, iç,
  kesit ve 3B görünüşlerinde, parça sayfalarında ve CNC dosyalarında yer alır.
- Yerini, kopyalarını ve birleşimlerini değiştirmek için levhanın sayfasında **Yerini ve birleşimlerini düzenle…**'ye
  basın: bağlı parça sayfası onu bütün kopyaları seçili ve bağlı olduğu yüzler işaretli açar. Düğmeleri (levha,
  **Eşit dağıt** / **Yüze koy**, **Adet**, hizalama) onu hemen değiştirir: her biri tek **Geri al** adımı. Boşluk ve
  kalınlık **Enter** ile uygulanır. Bir dolaba bağlı olmayan levhalar (bir duvardaki niş gibi) doğrudan bağlı parça
  sayfasında açılır.
- Formdaki bir yüzün yanındaki **⌖** (adımları **Tüm ayarları göster**, başlıklarına tıklamak ya da **Alt+1…5**
  açar) 3B'de tıklayacağınız bir sonraki yüzü alır; **Esc** ya da **Vazgeç (Esc)** beklemeyi bırakır.
- **Bağlı parça: nişe raf** dersi (**Dersler**) tıklayarak raf koymayı adım adım gösterir.

### Bağlı parçalarla dolap: yanlar, alt, üst, arkalık

Bir referans hacmin (ya da duvarların) içinde bütün bir gövdeyi bağlı parçalarla kurabilirsiniz.

1. Hacmin yüzlerine tıklayın: alt yüz alt tablayı, üst yüz üst tablayı, sol ve sağ yüz yanları yapar (yukarıda
   "Nereye tıklarsanız ne olur").
2. **Arkalık**: fareyi arkadaki yüze (hacmin arka yüzü, duvar) getirin. Dört yanı levhayla çevrili açıklık bulunur;
   satırda "Tıklayınca: ＋ Arkalık (Çakma) — 800 × 720 × 8 mm · MDF 8 mm" gibi yazar ve arkalık saydam görünür. Tek
   tıklama onu yapar (tek Geri al adımı): dört kenarı yanlara, alta ve üste bağlıdır; dolapların arkalığı gibi
   MDF 8 mm'dir.
3. Arkalığın sayfasında **Raf / Dikme / Ara levha** yerine **Çakma | Kanalda | Lambalı** seçilir (dolabın arkalık
   türleriyle aynı ölçüler): çakma arkalık yanların, altın ve üstün arka kenarlarını örter (800 × 720); kanalda
   arkalık dört levhaya 7 mm girer, arka yüzü arka kenarlardan 18 mm içeridedir ve dört levhaya 8 mm'lik kanal
   açılır; lambalı arkalık arka kenarlarla aynı hizadadır ve dört levhaya lamba açılır. Her değişiklik tek Geri al
   adımıdır; son seçilen tür bir sonraki arkalıkta da kullanılır.

- Bir yan kayınca ya da hacim genişleyince arkalık da uyar (aynı Geri al adımında).
- Gövdenin içinde raf ya da dikme varsa arkalık yine bütün gövdeyi kaplar.
- Yalnız levha olmayan bir yüzün önündeki açıklık arkalık önerir; bir levhaya (var olan bir arkalığa ya da bir
  dolabın arkalığına) tıklamak eskisi gibi raf önerir.
- Çakma arkalığın vida ya da çivisi henüz aksesuar listesine yazılmaz (birleştirmesi "—").

**Eski belgelerdeki serbest mobilya.** Serbest mobilya kaldırıldı; masa, sehpa, bank ve yatak artık dolap formuyla
yapılır (yukarıda "Masa, bank ve yatak"). Serbest mobilyalı eski bir belge açılınca bozulmaz: hacmi gizli bir referans
hacim, levhaları sıradan bağlı parçalar olur (ölçüleri, bağlantıları ve delikleri kalır); kapak ve çekmecelerinin
menteşe, ray ve kulp satırları gider.

---

## 4. Bir mutfak

Freeniture bütün bir mutfağı tek adımda kurabilir: odayı, dolapları ve cihazları.

**Mutfak** sayfasının adımları: **1. Hazır mutfaklar**, **2. Oda ve duvarlar**, **3. Pencere, kapı, kolon**,
**4. Akıllı mutfak**, **5. Cihazlar**, **6. Ada ya da yarımada**, **7. Kulp, menteşe ve aksesuar**, **8. Tezgâh**,
**9. Kontrol ve duvara sığdırma**. Bu sayfadaki seçimler de resimli karolardır.

Mutfağa dolap formundan da dolap ekleyebilirsiniz: yeni dolap aynı yükseklikteki dolapların yanına, arkası onların arka
çizgisine konur. Üst dolap alt dolaptan sığ olsa da ikisinin arkası duvarda birleşir (yukarıda "Konum: dolaplar yan
yana").

### Hazır mutfak

1. **Mobilya türü**'nde **Mutfak**'ı seçin.
2. **1. Hazır mutfaklar** adımında bir mutfağa basın. Örneğin **L mutfak 3,0 × 2,3 m**.
   Adası olan bir mutfak için **Adalı mutfak 4,2 × 3,8 m**'ye basın.
3. Projede zaten dolap varsa Freeniture sorar. Yeni bir projede kurmak için **Evet**'e basın.

![Hazır mutfaklar](guide/15_kitchen_templates.png)

Bir saniye sonra mutfak hazırdır:

![Hazır mutfak FreeCAD'de (bu resim FreeCAD'den alındı)](kitchen_3d.png)

### Duvarlar

1. **2. Oda ve duvarlar** adımını açın.
2. **Biçim** karolarından odanın şeklini seçin: **Tek duvar**, **L**, **U**, **Paralel** ya da **4 duvar**.
3. Duvar uzunluklarını yerinde ölçün ve yazın.
4. **✓ Oda değişikliklerini uygula**'ya basın. Duvardaki dolaplar duvarla birlikte kayar.

Duvarı yerinde ölçtüğünüzden uzun ya da kısa yazarsanız köşe dolabı köşesinde kalır; ona bitişik dolap sırası
onunla birlikte kayar. Fark sıranın öbür ucunda, duvarın yanında açılır. **Kontroller** adımı o boşluğa bir
dolgu önerir.

![Oda ve duvarlar](guide/16_kitchen_room.png)

**Duvar 1**, odada durduğunuzda solunuzdaki duvardır. Öbür duvarlar saat yönünde sıralanır.

### Pencere ve kapı

1. **3. Pencere, kapı, kolon** adımını açın.
2. **＋ Pencere**'ye basın. Pencere listeye eklenir.
3. Listeden pencereyi seçin.
4. **Duvar**'ı seçin: pencere hangi duvarda?
5. **Duvarın başından** ölçüsünü yazın. Duvara bakınca solunuzdaki uçtan ölçülür.
6. **Genişlik**, **Yükseklik** ve **Denizlik yüksekliği**'ni yazın.
7. **✓ Uygula**'ya basın.

![Pencere bilgileri](guide/17_kitchen_window.png)

Kapı ve kolon da aynı yolla eklenir; kapının **Menteşe** (**Solda**, **Sağda**) ve **Açılış** (**İçeri**,
**Dışarı**) yönü karolarla seçilir. Priz, su, gider ve gaz için listeden seçip **＋ Ekle**'ye basın.

> İpucu: Priz, su, gider ve gaz noktalarını işaretlerseniz Freeniture her cihazı onlara göre kontrol eder.
> Örneğin bulaşık makinesinin yakınında su ve gider, fırının yakınında priz olmalıdır.

### Akıllı mutfak

Odanız hazırsa bir duvarı Freeniture sizin için doldurabilir.

1. **4. Akıllı mutfak** adımını açın.
2. **Duvar**'ı seçin.
3. **Nasıl** için **Akıllı** ya da **Modül modül** karosunu seçin.

![Akıllı mutfak](guide/53_smart_kitchen.png)

**Akıllı**: istediklerinizi işaretleyin: **Buzdolabı (uçta boy dolap)**, **Fırın ve ocak (davlumbazlı)**,
**Evye ve bulaşık makinesi**, **Üst dolaplar**. Bunlar duvarın boş kısmına mutfak kurallarına göre yerleşir:

- evye pencerenin ortasına, bulaşık makinesi evyenin yanına gelir;
- evye ile ocak arasında en az 600 mm tezgâh kalır; ocak duvardan ve boy dolaptan en az 300 mm uzakta durur, yanına
  çekmeceler gelir;
- kalan yer 300–900 mm'lik standart genişliklerle dolar;
- pencerenin önüne üst dolap konmaz, ocağın üstüne davlumbaz gelir;
- kapı, kolon ve var olan dolaplar atlanır; mutfakta zaten olan bir cihaz ikinci kez eklenmez.

Önizleme satırı modülleri soldan sağa ve çalışma üçgenini yazar. **↻ Başka bir öneri** başka iyi bir yerleşim
gösterir (buzdolabı öbür uçta, evye ile ocak yer değiştirmiş, başka genişlikler, başka kapak / çekmece karışımı).
Beğenince **＋ Duvarı doldur**'a basın: tek **Geri al** adımıdır.

**Modül modül**: **Çekmeceli dolap**, **Kapaklı dolap**, **Evye dolabı**, **Bulaşık makinesi**, **Fırın ve ocak**,
**Buzdolabı dolabı**, **Kiler dolabı**, **Üst dolap** ve **Davlumbaz** düğmeleri. **Genişlik** (**Olağan genişlik** ya
da 300–900 mm) ve **Üstüne üst dolap (ocağın üstüne davlumbaz)** seçilir. Her tıklama modülü duvardaki ilk boş yere
ekler.

- **Çalışma üçgeni**: buzdolabı – evye – ocak. Her kenarı 1,2–2,7 m, toplamı 4,0–7,9 m olmalıdır. Tek sıra mutfakta
  evyenin buzdolabı ile ocağın arasında ve ikisinden de en az 600 mm uzakta olması aranır.
- L köşede ikinci duvar, birinci duvarın köşedeki dolabından sonra başlar. Köşe dolabı kendiliğinden konmaz: hazır L
  mutfak şablonunu ya da dolap formunu kullanın.

### Cihazlar

1. **5. Cihazlar** adımını açın.
2. Resimli kutucuklardan bir cihaza basın: **Buzdolabı**, **Fırın**, **Mikrodalga**, **Bulaşık m.**, **Çamaşır m.**,
   **Ocaklı fırın**, **Ocak**, **Evye**, **Davlumbaz**.
3. Altındaki listeden modelini seçin; her model ölçüleriyle yazar.
4. **Yeri** karolarından birini seçin: **Alt dolap**, **Boy dolabı**, **Üst dolap**, **Boşlukta** ya da
   **Tezgâhta**.
5. **Nereye**: **Bir sonraki boş yer** (yeni bir dolap) ya da projedeki uygun bir dolap (önce seçili olan): ankastre
   fırın, mikrodalga ya da buzdolabı bir boy dolabına ya da alt dolaba, evye ve ocak bir alt dolabın tezgâhına girer.
   **Duvar**'ı **Otomatik** bırakırsanız Freeniture ilk boş yeri bulur.
6. **＋ Cihaz ekle**'ye basın. Cihazın boşluğu ya da dolabı doğru ölçüde yapılır; tek **Geri al** adımıdır.

![Cihazlar](guide/18_kitchen_appliances.png)

- Ne olacağı eklemeden önce tek satırla yazar ("Onun için 1. duvarda, başından 1200 mm ötede 600 mm'lik bir alt
  dolap." gibi). Davlumbaz kendiliğinden ocağın üstüne gelir.
- Cihaz sığmıyorsa nedeni yazılır (duvar dolu, dolabın içi dar, dolapta zaten cihaz var …) ve düzeltme düğmeleri
  çıkar: "2. duvara" ya da daha dar bir model gibi. Birine basınca o seçilir; sonra **Ekle**'ye basın.
- Evye ve ocak tezgâha açılır; evyenin altına cihaz konmaz.

> İpucu: Cihaz ölçüleri her markada biraz farklıdır. Cihazın montaj kâğıdına bakın.
> Ölçüyü **Oda** sekmesindeki **Cihaz kataloğu**'nda değiştirebilirsiniz.
> Davlumbazın baca çapını ve ocağın üstündeki yüksekliğini de orada yazarsınız.

### Ada ve yarımada

Ada, dolap sırasının karşısında serbest durur. Yarımada, dolap sırasının ucundan odaya döner.

1. **6. Ada ya da yarımada** adımını açın.
2. **Ne** için **Ada** ya da **Yarımada** karosunu seçin.
3. **Karşısındaki sıra**'dan duvarı seçin.
4. **Uzunluk**'u yazın. Kutu, odaya sığan değerde durur.
5. **Sıraya geçiş koridoru**'nu yazın. Çalışılan yerde en az 1000 mm bırakın.
6. **Arka taraf** için **Oturmalı** karosunu seçin (ya da **Oturmasız**). Oturmalıda tezgâh arkadan 300 mm taşar; bar
   tabureleri sığar.
7. **＋ Ada ekle**'ye basın.

![Ada ya da yarımada](guide/27_kitchen_island.png)

Adanın arkasına ve uçlarına dekor panel gelir. Planda ada ile sıra arasındaki geçiş ölçülüdür:

![Adalı plan](guide/28_island_plan.png)

> İpucu: Oda adaya yetmiyorsa düğme gri kalır. Altındaki yazı nedenini söyler.

### Kulp, menteşe ve aksesuar

**7. Kulp, menteşe ve aksesuar** adımı mutfağın donanımını tek yerden verir.

1. Üstte **Seçili dolap** ya da **Her dolap** (bütün mutfak) seçin. Seçili dolap için 3B görünümde ya da dolap
   listesinde bir dolaba tıklayın.
2. **Kulplar** (karolar ve kulp galerisi), **Menteşeler** (**Menteşe sistemi**) ve **Çekmece rayları** (**Ray tipi**
   karoları ve **Çekmece rayı sistemi**) seçilir; her seçimin altında neyi değiştirdiği yazar. Dolaplar şu an farklıysa
   bu da yazar; uygulayınca hepsi aynı olur.
3. **Aksesuarlar** seçili dolabın alabildikleridir: L köşede yonca (**Köşe donanımı**), kör köşede çekilir köşe
   sistemi, **Çekmeli sepetler** (**Yok**, **En altta**, **Her boşluk**) ve tek kapaklı dolapta **Kapak açılışı**
   (amortisörlü yukarı açılan kapak). Aksesuarlar dolap dolap seçilir.
4. **✓ … için uygula** ya da **✓ Her dolaba uygula** düğmesine basın: yalnız değişenler uygulanır, tek **Geri al**
   adımıdır.

Freeniture henüz çatal kaşıklık, çekmeli çöp kovası, tabaklık ve şişelik çizmez.

### Tezgâh

**8. Tezgâh** adımı bütün alt dolapların üstündeki tezgâhı birlikte değiştirir: **Tezgâh malzemesi**, **Kalınlık**
ve **Kapak önünden taşma**. Altında tezgâhın kaç alt dolabın üstünde olduğu ve tezgâh delikleri (evye, ocak)
listelenir. **✓ Bütün tezgâha uygula** tek **Geri al** adımıdır. Henüz tezgâhlı alt dolap yoksa adım önce bir duvarı
doldurmanızı (4. adım) ya da evye, ocak veya alt dolap eklemenizi söyler.

### Kontroller

1. **9. Kontrol ve duvara sığdırma** adımını açın.
2. Freeniture'ın bulduğu şeyler listelenir.
3. 🔧 işaretli satırı Freeniture kendisi düzeltebilir. Satırı seçin ve **Bunu düzelt**'e basın.
4. Hepsini birden düzeltmek için **Bütün dolap sıralarını duvara sığdır**'a basın.

![Kontroller](guide/19_kitchen_checks.png)

ⓘ işareti bilgi içindir. ⚠ işareti sizin bakmanız gereken bir sorundur.

### Oda çizimi

**Çizimler ve listeler**'de **Oda** sekmesini açın. Plan ve her duvarın görünüşü buradadır.
**Oda çizimi PDF** ile ölçekli çizimi, **Cihaz listesi CSV** ile cihaz listesini kaydedin.
**TechDraw sayfası** aynı çizimi FreeCAD'in kendi çizim sayfası olarak yapar.

![Oda sekmesi](guide/21_room_tab.png)

![Oda çizimi PDF'in ilk sayfası](guide/22_room_pdf.png)

### Montaj resmi

**Oda** sekmesinde **Oda çizimi PDF**'in yanındaki **Montaj resmi PDF**, sahadaki montajcı için A4 yatay bir belge
yapar. Odası olmayan projede düğme tek cümleyle oda gerektiğini söyler.

- **1. sayfa: montaj föyü**: iş sırası; montajdan önce kontroller; bitmiş zeminden yükseklikler; montaj için
  gerekenler (ayaklar, tezgâh birleşimleri ve cıvataları, üst dolap askıları, askı rayı, dübel ve vidalar); montaj
  sırasına göre dolaplar ve üretim kimlikleri; uyarılar.
- **2. sayfa**: montaj numaralı plan. Sonra dolabı olan her duvar, her ada ve yarımada kendi sayfasını alır.
- **Numaralar montaj sırasıdır**: önce boy dolaplar, sonra alt dolaplar, sonra üst dolaplar; her biri iki duvarın
  birleştiği köşeden dışarı doğru. Cihaz boşlukları ölçülür ama numaralanmaz.
- **Duvar sayfaları**: köşeden (0) birikimli ölçüler ve parça ölçüleri (dolap, dolgu / yan panel, boşluk); toplamları
  duvar boyunu tutar (✓; tutmazsa uyarı). Sağda zeminden yükseklikler: baza / ayak, tezgâh üstü, üst dolap altı, askı
  rayı, üst dolap üstü. Askı rayı ve dübel noktaları kırmızı kesik çizgiyle çizilir. Tesisat noktalarının yanında
  yüksekliği (↑) ve köşeden uzaklığı (↔) yazar. Dolap yanının ya da tezgâh kenarının arkasında kalan ya da ray
  dübeline 100 mm'den yakın noktalar kırmızı halkayla işaretlenir ve uyarılarda yazar.
- Askı rayı Freeniture'ın kendi aksesuarlarında olmadığı için standart bir kabulle çizilir: rayın üst kenarı üst
  dolabın üstünden 30 mm aşağıda, dübeller uçlardan 50 mm içeride ve en çok 400 mm arayla. Kendi askınızın katalog
  sayfasıyla karşılaştırın.

---

## 5. Masa ve sandalye

> **Deneysel.** Masif mobilya henüz üretim için değildir ve varsayılan olarak gizlidir. Bu bölüm yalnız **⚙ ▸ Gizli
> menüler**'de **Deneysel özellikleri göster** işaretliyken geçerlidir (aşağıda "Gizli menüler"). Levhadan masa,
> sehpa, bank ve yatak için dolap formunu kullanın (yukarıda "Masa, bank ve yatak").

Masif ahşaptan masa, sehpa, bank ve sandalye de yapabilirsiniz.

1. **Mobilya türü**'nde **Masif mobilya**'yı seçin.
2. **Ne yapıyorsunuz?** karolarından birini seçin: **Masa**, **Sehpa**, **Bank**, **Sandalye** ya da **Sehpa ayaklı**.
   **Ayak biçimi**, **Alt kayıtlar**, **Tabla bağlantısı**, **Sandalye sırtı**, **Kayıt-ayak birleştirmesi**, zıvana
   uçları ve **Dönüş** de resimli karolarla seçilir.
3. **Şablon** listesinden birini seçin. Örneğin **4 kişilik yemek masası**. Form hemen dolar.

![Masif mobilya](guide/23_solid_table.png)

4. Adımları sırayla açın: **Ölçüler**, **Ayaklar**, **Kuşaklar ve alt kayıtlar**, **Tabla**, **Birleştirmeler**,
   **Ahşap**, **Konum**. Değiştirmek istediğinizi değiştirin.

![Sandalyenin ölçüleri](guide/24_solid_chair.png)

5. **＋ Mobilyayı ekle**'ye basın.
6. Sonra değiştirmek için mobilyayı listeden seçin, değeri değiştirin, **✓ Değişiklikleri uygula**'ya basın.

**Çizimler ve listeler**'deki **Masif ahşap** sekmesinde çizim, **Kereste listesi** ve birleştirmeler görünür.
**Teknik çizim PDF** ve **Kereste listesi CSV** buradan kaydedilir.

![Masif ahşap sekmesi](guide/25_solid_tab.png)

> İpucu: Bir projede dolaplar ve masif mobilyalar birlikte durabilir. Mutfak masası mutfağın yanına eklenir.

7. **Sehpa ayaklı masa** ve kolçaklı sandalye şablonları (**Kolçaklı yemek sandalyesi**, **Kolçaklı sandalye,
   torna ön ayaklar**) aynı listelerdedir. **Birleştirmeler** adımında **İki zıvananın buluştuğu yer** uçları
   gönyeli zıvanayı, **Alt kayıt zıvanaları** geçme, kamalı ya da (sehpa ayaklı masada) kilit kamalı zıvanayı
   sunar. **Ayaklar** adımında **Ayakların dışa açısı** ayakları dışa açar.
8. **Yalnızca bir parça**: listeden mobilyayı seçin, **Tek bir parçayı değiştir…**'e basın, parçayı seçin
   (örneğin **Ön Sol Ayak**), değeri değiştirin (**Daha uzun ya da kısa (terazileme)**: + 4 mm) ve **Bu parçaya
   uygula**'ya basın. Üstteki liste bu ayarların hepsini **Kurala dön** düğmesiyle gösterir. Her biri tek Geri
   Al adımıdır.
9. **Masif ahşap** sekmesindeki **Kesim planı PDF** parçaları kaba kalaslara yerleştirir (kalasların en uzun
   boyu, olağan genişliği, uç çatlak payı, kabuklu kenar payı ve testere payı kereste listesinin altında
   ayarlanır) ve kesimleri sırasıyla basar.

> İpucu: Düz olmayan zeminde masa sallanıyorsa, kısa kalan ayağı birkaç mm uzatın: tabla düz kalır, yalnız o
> ayak değişir.

---

## 6. Atölyeye gönderme

Atölyenin istediği her şey **Çizimler ve listeler**'dedir. Her dosya için Freeniture nereye kaydedeceğinizi sorar.
Var olan bir dosyanın üzerine sormadan yazmaz.

### Kesim listesi CSV

1. **Kesim listesi** sekmesini açın.
2. **Kapsam**'da **Tüm proje** ya da **Seçili dolap**'ı seçin.
3. Aynı ölçüdeki parçaları tek satırda görmek için **Aynı parçaları grupla**'yı işaretleyin.
4. **CSV biçimi**'ni seçin: Excel için **Excel (yerel ondalık işareti)**, ebatlama programı için
   **Ebatlama optimizasyonu (içe aktarma)**, kendi sütunlarınız için **Sütunlarım (Excel)** (aşağıda).
5. Aynı satırdaki **Kesim listesi CSV** düğmesine basın.

Tabloda ve rapordaki kesim listesinde kesim ölçüsü iki ayrı sütundur: **Kesim boyu** ve **Kesim eni**. Excel'e
kopyalayınca da her ölçü kendi hücresine gider.

**Kendi sütunlarım.** CSV biçiminin yanındaki **Sütunlar…** düğmesi bir pencere açar: işaretli sütunlar üstte,
dosyadaki sırayla; ötekiler altta. İşaretlediğiniz sütun dosyanın sonuna eklenir, işaretini kaldırdığınız çıkar;
sürükleyerek ya da ▲ ▼ ile sıralarsınız. Altta "Dosyada: …" satırı sırayı gösterir. **Varsayılan** atölye listesine
döner (Parça kimliği, Parça, Dolap, Adet, Kesim boyu, Kesim eni, Kalınlık, Malzeme, Desen, Bantlar). **Tamam**'a
basınca biçim **Sütunlarım (Excel)** olur: yalnız seçilen sütunlar, seçilen sırayla; Excel biçimi gibi arayüz dilinin
ondalık işareti ve liste ayırıcısıyla (Türkçede 551,2 ve noktalı virgül).

- Seçilebilen sütunlar: Parça kimliği, Parça, Dolap, Adet, Kesim boyu, Kesim eni, Bitmiş boy, Bitmiş en, Kalınlık,
  Malzeme, Desen, Döndürülebilir, Bantlar, Bant L1, Bant L2, Bant W1, Bant W2 (her kenarın bant kalınlığı; boş = bant
  yok), Bant kalınlığı, Kenar bandı kodu, Kenar bandı (m), Alan (m²), Delikler, Biçim köşeleri, Kenar uzunlukları,
  Kenar profilleri.
- Seçim genel bir ayardır: bütün projelerde geçerlidir, program kapanıp açılınca da kalır.

Kesim listesinde ayrıca **Kenar profilleri** (pah, radius, oluk), **Biçim** (biçimli kesilen parça) ve Formniture
tasarımı ("Formniture: Katedral") yazar (yukarıda "İşlemler", "Biçim" ve "Formniture").

Her bantlı parçanın satırında **kenar bandı kodu** yazar (kendi bandı, yoksa o kalınlığın varsayılan bandı; ebatlama
dosyasında `EdgeBand` sütunu). Biçimli kesilen bir levhanın (eğimli tavan altındaki bir bölme gibi) satırında ayrıca
**biçim köşeleri** (`boy/en` çiftleri, levhanın çevresi sırasıyla) ve her kenarın **gerçek uzunluğu** vardır; bantlı
kenarın uzunluğunun yanında `*` durur. Etiketlerde de malzeme satırında ve bant çiziminin altında bandın kodu yazar.

![Kesim listesi](guide/08_cut_list.png)

**Levha planı** sekmesi parçaların levhaya nasıl dizileceğini gösterir. **Testere payı** ve
**Kenar tıraşı**'nı kendi makinenize göre yazın.

- **Plan hedefi**: **En az fire** (varsayılan) ya da **Büyük artık bırak**. Program ebatlama planını birkaç yoldan dener
  (parça sırası, yer seçimi, kalan alanın bölünmesi, ilk ya da en dolu levha) ve hedefe göre en iyisini seçer. İkisi
  de önce en az levhayı kullanır; seçim katalogla birlikte saklanır. Router (CNC) planının kendi seçimi değişmedi.
- Her levha türü için bir özet: levha sayısı, fire m² (%), kullanılabilir artık m² ve kaç parça olduğu, en büyük
  artığın ölçüsü. Saklanmaya değer artık en az 300 × 100 mm'dir (stoktaki eşik); levha resimlerinde yeşil kesik
  çizgiyle gösterilir. Aynı özet ve yeşil artıklar üretim raporunun "Levha planı" bölümünde de vardır.

![Levha planı](guide/09_sheet_plan.png)

### Etiketler

Her parçaya kesimden sonra yapıştırılacak bir etiket çıkar.

1. **Üretim** sekmesini açın.
2. **Etiketler** bölümüne inin.
3. **Hangi parçalar** ve **Etiket ölçüsü**'nü seçin.
4. Yarım kullanılmış bir etiket kâğıdı için **Başlangıç etiketi**'ni yazın.
5. **Etiket PDF**'e basın ve yazdırın.

![Üretim sekmesi](guide/11_production_labels.png)

![Etiket kâğıdı](guide/14_labels_pdf.png)

Her parçanın **M1-D1-01** gibi bir kimliği vardır: proje kodu, dolap numarası, parça numarası.
Aynı kimlik kesim listesinde, etikette, delik planında ve CNC dosyalarında yazar.
Bantçı için **Bantlama listesi CSV** de aynı sekmededir.

> İpucu: **Etiket alanları…** etikette neyin yazacağını seçer. **Alanları serbest yerleştir**'i işaretlerseniz
> her yazıyı, barkodu ve QR kodu etiket üzerinde fareyle sürükleyebilirsiniz; sağ alt köşesinden çekince
> büyür. Kutular 1 mm'lik ızgaraya oturur. Barkod okunamayacak kadar küçülürse Freeniture uyarır.

### CNC dosyaları

1. **Delikler** sekmesini açın.
2. Soldan bir parça seçin. Delikleri resimde ve tabloda kontrol edin.
3. **CNC dosyaları:** satırında istediklerinizi işaretleyin: **DXF çizimleri**, **G-kodu (3 eksen router)**,
   **SVG önizleme**; alttaki satırda **Levha programları**, **İkinci yüzler** (levha programlarıyla, iki yüzü de
   delinen parçalar için), **Kenar programları** (dik bağlama), **Yatay delme** (yatay delme ünitesi olan
   makineler); üçüncü satırda **woodWOP MPR (Homag)**: Homag makineleri için her panel tarafına bir woodWOP
   programı. Yanında *Deneysel — makinede denenmeden üretime vermeyin* yazar: önce woodWOP'ta açıp hurda bir
   levhada deneyin.
4. G-kodu için önce **Makine profili…**'ne basın ve makinenizin ayarlarını girin. **Takımlar** sekmesinde bıçak
   türleri parmak freze, matkap, **V-bıçak** ("V açısı °" sütunuyla) ve **küre uç**tur. Standart profilde T7 V-bıçak
   90° Ø32 ve T8 küre uç Ø12 hazır gelir (Formniture'ın katalog tasarımları için).
5. **CNC programları…**'na basın (aşağıda).

![Delikler sekmesi ve CNC seçenekleri](guide/10_holes_cnc.png)

**CNC programları…** tek ve sade bir ekran açar. **Çizimler ve listeler**'in üstünde (her sekmeden), **Delikler**
sekmesinde, **Freeniture ▸ Çıktılar** menüsünde ve **Levha planı** sekmesindeki **Levha programları ve levha
sayfaları…** düğmesiyle (levha programları işaretli) açılır. Dört adım vardır:

1. **Ne yapılacak**: **Levha programları** (levha başına delen ve parçaları kesen bir program (.nc) ve operatör için
   levha sayfaları PDF), **Parça başına delme programları** (her parçanın her büyük yüzü için bir program) ve **Parça
   başına DXF çizimleri** (kendi CAM programınız için). Seyrek biçimler **Daha fazla seçenek ▸** altındadır: ikinci
   yüzler, kenar programları, yatay delme, SVG resimleri, woodWOP MPR (Homag, deneysel) ve **Bıçak Yöneticisi…**.
2. **Hangi dolaplar için**: **Bütün proje** ya da **Seçili dolap**.
3. **Makine**: makine profili tek satırda (ad, kontrol ünitesi, birim, sıfır köşesi); **Değiştir…** makine profilini
   açar.
4. **Nereye**: klasör (**Seç…**). Freeniture içinde yeni bir klasör açar (`CNC_proje_tarih`).

**CNC programlarını hazırla**'ya basın. Sonunda yazılan dosyalar türlerine göre sayılır (NC programları, DXF
çizimleri, levha sayfaları …) ve **Klasörü aç** klasörü açar. Klasörde ayrıca `holes.csv` (bütün delikler) ve
plakaların nasıl bağlanacağını anlatan `README.txt` vardır. Seçimler Delikler sekmesindeki işaretlere de yazılır.

**Levha planı** sekmesinde ayrıca **Levha planı PDF** vardır: parçaların levhalara yerleşimi, ebatlama için levha
başına bir sayfa.

**⚠ Her G-kodu programını önce makinenizde boşta (havada) deneyin. Takımları, bağlamayı ve sıfır noktasını
kontrol etmeden levhayı kesmeyin.**

Elle delecekseniz **Delik planı PDF** her yüzü numaralı deliklerle çizer. İsteğe bağlı pilot delikler (açılı
çektirme ve menteşe kabı vidaları) kesik çizgiyle çizilir; kenar profilleri turuncu, Formniture tasarımı mor
çizgilerle görünür; kavisli levhanın büyük yüzleri düz açınımıyla çizilir.

### Bıçak Yöneticisi

**Bıçak Yöneticisi…** makinenin bütün bıçaklarını gruplu ve resimli gösterir: düz frezeler (köşe radyüslü olabilir),
V-bıçaklar, küre uçlar, kenar bıçakları (pah, yuvarlatma, oluk), profil bıçakları (DXF) ve matkaplar. Şuralardan
açılır: **⚙ ▸ CNC ve makine**, **CNC programları…** ekranının **Daha fazla seçenek ▸** bölümü, Delikler sekmesindeki
CNC çıktıları, makine profilinin **Takımlar** sekmesi, Formniture paneli ve araç çubuğu.

- Her bıçakta yalnız kendi türünün alanları vardır: ad, takım numarası (T), çap, açı, radyüs, uç / pilot Ø, kesme
  boyu, sap Ø, devir, ilerleme, dalma, paso derinliği, yanal adım, not.
- Altında **önizleme**: bıçak yandan (kesici kısım mavi, sap gri, ölçüleriyle) ve seçilen derinlikte tahtada açtığı
  kesit; kenar bıçağında kenarda açtığı profil.
- **+ Yeni** (türünden), **DXF'ten…** (yandan çizilmiş bir bıçak, mm ya da inç; bütün ya da yarım çizim; sap ayrılır;
  düz freze, V-bıçak ve küre uç kendiliğinden tanınır, gerisi profil bıçağı olur; "ters çevir" ve "eksen öbür
  tarafta" ile önizlemede düzeltilir), **Kopyala**, **Sil**, **Standart bıçakları ekle** (3–20 mm düz frezeler,
  60/90/120° V, küre uçlar, pah, R3/R6 yuvarlatma, R8 oluk), **DXF olarak kaydet…**. **Kaydet**'e basana kadar hiçbir
  şey değişmez.
- Kenar profilleri: kütüphanede uygun pah (90°), yuvarlatma ya da oluk bıçağı varsa G-kodu profili kendisi işler;
  yoksa eskisi gibi "profil frezesiyle işleyin" uyarısı yazar. Standart profilde V90 45° pahları işler.
- Formniture'da profil bıçağı tasarıma adıyla girer ve 3B modelde, CNC'de kendi kesitiyle işler (yukarıda
  "Formniture: kapak tasarımcısı").

### Teknik çizim PDF

1. **Teknik çizim** sekmesini açın.
2. Sağdaki listeden **Formdaki dolap** ya da **Projedeki tüm dolaplar**'ı seçin.
3. **Çizim PDF**'e basın.

A4 yatay, gerçek ölçekte (1:10, 1:20…) bir sayfa çıkar: ön görünüş, iç görünüş, yan kesit, 3B resim ve antet.
Raf aralarındaki çekmecelerin gövde kenarlarının üstüne binen klapaları yan kesitte de çizilir; yan kesitin derinlik
ölçüsü klapalarla birlikte verilir (ör. 560 + 18 = 578).
Ardından dolabın her parçası sırayla kendi sayfasında gelir: ön, yan ve üst görünüş (ölçülü; ön görünüş her zaman
parçanın geniş yüzüdür, yan ve üst görünüş cumbalarıdır), görünüşlerde kırmızı delikler ve kanallar (bakılan
yüzdekiler düz, arka yüzdekiler ve cumba delikleri kesikli), yanda parçanın perspektif görünüşü, altında parça kimliğinin barkodu ve karekodu (etiketteki gibi). İstemezseniz
**PDF: her parça için bir sayfa** işaretini kaldırın. Dolaba yerleştirilmiş bağlı parçalar o dolabın parçalarından
sonra, hiçbir dolapta olmayan bağlı ve tuval levhaları çizimin sonunda kendi sayfasını alır: biçimli kesilen bir
levha (eğimli tavan altındaki bir bölme gibi) kesildiği haliyle, her kenarı gerçek uzunluğuyla çizilir; bantlı
kenarlar kalındır.

Kavisli levha görünüşlerde yayıyla (görünüşe göre kesit ya da kapladığı alan), biçimli levhalar kendi dış hatlarıyla
çizilir; yan kesit kavisi ve kavise göre kesilmiş levhaları keser. Yan kesit malzemeye göre taranır (aşağıda
"Teknik resim: paftalar").

![Teknik çizim PDF'in bir sayfası](guide/13_drawing_pdf.png)

### Teknik resim: paftalar

**Teknik resim** sekmesi (Teknik çizim'in yanında) projenin paftalarını tutar.

- **＋ Pafta** yeni bir pafta açar: kâğıt A4, A3, A2, A1 ya da A0, yatay ya da dikey. Her paftada çerçeve ve antet
  vardır (Ölçek, Pafta adı, Ürün adı, Ürün kodu, Çizen, Kontrol, Açıklama, tarih, firma ve logosu). Antet yazıları
  sağdaki alanlardan girilir; ürün adı ve kodu boşsa projeninki, logo ve firma **⚙ ▸ Firma ve teklifler**'den gelir.
- Bir **Dolap** seçip **3 görünüş**'e basın: ön, üst ve sol yan görünüş tek tıkla, Avrupa metoduna (birinci açı
  izdüşümü, epür) göre konur: üst görünüş ön görünüşün altında, sol yan görünüş sağında; hizalı (üst görünüşün
  genişliği ve yan görünüşün yüksekliği ön görünüşle aynı çizgide) ve aynı ölçekte. Üçü paftanın sol üst köşesine,
  ölçülere yer bırakarak konur.
- Tek görünüşler araç çubuğundaki **Görünüş** menüsündedir: **Ön görünüş**, **Yan görünüş** (dolabın sağdan
  görünüşü), **Üst görünüş** ve **Sol yan görünüş** (dolabın soldan görünüşü; önü resmin sağında). Görünüş paftada
  boş bir yere, sığdığı standart ölçekte konur. Her görünüş **sürüklenerek** istediğiniz yere taşınır. Seçili
  görünüşün ölçeği **Ölçek** listesinden değişir (5:1 … 1:50).
- Seçili görünüş **ok tuşlarıyla** da taşınır: her basış 1 mm, **Shift** ile 10 mm; art arda basışlar tek **Geri al**
  ile geri alınır.
- **Ctrl + tıklama** birden fazla görünüşü seçer (yeniden Ctrl + tıklama seçimden çıkarır). Seçililerden birini
  sürüklemek hepsini birlikte taşır; ok tuşları ve **Kaldır** (Delete) da hepsine uygulanır.
- **Kesit**: düğmeye basıp bir ön, yan, üst ya da sol yan görünüşün üzerinde sürükleyin; yukarı-aşağı dikey, yana yatay kesit
  çizgisi verir. Kesit (A–A) görünüşün yanına konur. Kesit çizgisi sürüklenerek görünüş boyunca kaydırılır, kesit
  hemen değişir. **Yönü çevir** kesite öbür taraftan baktırır.
- **Detay**: düğmeye basıp bir görünüşte ya da kesitte detayın merkezine basın ve **daireyi** dışa doğru sürükleyin.
  Detay (B) kendi ölçeğinde (yaklaşık 70 mm çapında) yanına konur; daire sürüklenerek kaydırılır. Hiçbir şey almayan
  daire reddedilir ("Daire çizimden hiçbir şey almıyor…"). Kesitten alınan detayda ölçü zincirleri vardır (bağlantı
  elemanı deliklerini ölçmez).
- **Ölçü**: araca basıp bir görünüşte (kesit ve detayda da) bir noktadan diğerine sürükleyin; uçlar köşelere yapışır.
  Yana sürüklemek genişlik, yukarı ya da aşağı yükseklik, **Shift** ile iki nokta boyunca ölçer. Ölçü ISO 129'a göre
  ince uzatma çizgileri, dolu oklar ve üstünde değeriyle çizilir; dikey ölçü sağdan okunur. Araç açık kalır, art arda
  ölçü çizersiniz; **Esc** bırakır. Ölçü çizgisi sürüklenerek kaydırılır; seçip **Delete** ile silinir. Ölçüler
  görünüşe bağlıdır: görünüş taşınınca ya da ölçeği değişince onunla gider, görünüş silinince silinir.
- **Toplam ölçüler**: seçili (hiçbiri seçili değilse bütün) ön, yan, üst ve sol yan görünüşlerin genişliğini ve
  yüksekliğini tek tıkla koyar; zaten olan ölçü ikinci kez konmaz. Ölçü uçları ayakların köşelerine de yapışır (ayak
  dahil toplam yükseklik).
- Tekerlek yakınlaştırır, orta tuş (ya da Boşluk + sol tuş) kaydırır, **Sığdır** paftayı pencereye sığdırır.
  **Kaldır** (Delete) seçili görünüşü ondan alınan kesit ve detaylarla kaldırır.
- **Geri al** ve **Yinele**: sekme öndeyken ve klavye ondayken **Ctrl+Z** paftadaki son değişikliği geri alır,
  **Ctrl+Y** (ya da Ctrl+Shift+Z) yeniden yapar; bu sırada dolapların FreeCAD'deki geri alması çalışmaz. Sekmenin üst
  satırında **Geri al**'ın yanında **Yinele** düğmesi vardır; geri alınacak ya da yinelenecek bir şey yoksa altta bunu
  söyleyen bir not çıkar. Bir yazı kutusunun (pafta adı, çizen …) içindeyken Ctrl+Z o kutudaki yazıyı geri alır.
  Dolaptaki bir değişikliği geri almak için 3B görünüme dönüp Ctrl+Z'ye basın ya da FreeCAD'in **Düzen ▸ Geri al**
  menüsünü kullanın.
- Her değişiklik proje dosyasına hemen kaydedilir. **PDF kaydet**: her pafta kendi kâğıt boyutunda, gerçek ölçekte
  bir sayfa olur.

**Görünüş ayarları.** Paftada bir görünüşe, kesite ya da detaya (ya da kesit çizgisine, detay dairesine) **çift
tıklayınca** ayarları açılır: ölçek (listeden ya da yazarak: 1:3, 3:1), kâğıttaki yeri (soldan, üstten mm), başlığını
göster, **Gizli çizgiler kesikli**; kesit ve detayda harf ve deliklerdeki vida, kavela ve bağlantı elemanlarını çiz;
kesitte kesit yeri (mm), öbür taraftan bak ve **Gösterilen bağlantı** (önce bağlantı elemanı: minifiks, vida
(varsayılan); önce kavela; kesite en yakını); detayda daire yarıçapı ve ölçü zincirlerini göster. Paftada başka bir
görünüşün kullandığı harf ve hiçbir şey almayan daire reddedilir.

**Çizgiler.** Görünen kenarlar ince, görünüşün dış kenarı daha kalın (0,6 mm; ekranda yaklaşık 1 piksel fazla)
çizilir. Ön, yan, üst ve sol yan görünüşler dolabın **ayaklarını** (ayarlı ayaklar da) ve **kulplarını** da çizer;
üstten bakışta dolabın altında kalan ayaklar kesik çizgiyle görünür.

**Gizli çizgiler.** Ön, yan, üst ve sol yan görünüşlerde (ve onlardan alınan detaylarda) teknik resim kuralına göre
(ISO 128) önündeki bir levhanın arkasında kalan kenarlar ve levhaların içindeki delikler, bağlantı elemanı yuvaları
(eksantrik, kavela, vida, menteşe kabı…) ve kanallar ince, daha soluk gri kesik çizgiyle çizilir. Ağzı bakana dönük ve önü açık bir
delik ya da kanal düz çizgiyle çizilir. Çakışan gizli çizgilerin kesikleri örtüşür; küçük deliklerde kesikler kısalır.
Kâğıtta 1 mm'den küçük delikler (1:10'da raf pimi) çizilmez. **Gizli çizgiler kesikli** kapatılırsa eskisi gibi
öndeki parça arkadakini örter; ayar projede saklanır, PDF de aynı çizer.

**Taramalar** siyah-beyaz teknik resim taramasıdır ve malzemenin türünden ve adından kendiliğinden gelir: Suntalam
(yonga levha, DIN 919: her yöne kısa çizgiler ve noktalar; iki yüzde laminat çizgisi), MDF Lam / MDF Lake (levha
boyunca ince kesik çizgiler; laminat ya da boya çizgisi), HDF (daha sık), Kontrplak (gerçek kalınlıktan katmanlar),
masif ahşap (lif yönüne dik kesitte yıllık halkalar, boyuna kesitte lif çizgileri), metal (ISO 128, 45° çizgiler:
kulplar, metal ayaklar), plastik (çapraz çizgiler: ayarlı ayaklar, mandallar), cam. Desenler levhayla birlikte döner.
Taramayı malzemeye göre değiştirmek ya da .pat dosyasından almak için **Levha stoku ▸ Malzemeler**'deki **Tarama**
sütununa bakın (aşağıda "Levha stoku ve malzemeler").

**Kesitte görünenler**: kesilen levhalar (kanallar, delikler, menteşe kapları, pah / radius / oluk profilleri, gönyeli
çerçeve kapakların gönye kesimleri, kenar bantları, laminat ya da lake yüzler), dolabın kendi tezgâhı, kesilen
hırdavat (kulp, ayak, profil, cam) ve kesitin arkasında kalanlar ince çizgiyle. Kavisli ve biçimli levhalar
kendi biçimleriyle, kanalları ve kaplamalarıyla çizilir.

- Bağlantı elemanları deliklerin içinde sembolik çizilir (üreticinin kendi parçası değil): kavela (ahşap, kanallı),
  vidalar (konfirmat, cep, kutu, ön yüz, menteşe ve ray vidaları: dişli; başı ve havşası koyu), minifiks ve Rafix
  (eksantrik gövde tornavida yuvasıyla, dişli cıvata), raf pimi ve gizli destek, menteşe kabı, ayak dübeli. Ayar
  delikleri ve boş bırakılan delikler boş kalır. Boyuna kesitte gövde ve dişler, enine kesitte daire (vida başında
  yıldız, eksantrikte yuva) görünür.
- Kesit bir bağlantının tam içinden geçmese de her birleşimde (dikme–alt tabla gibi) kesite en yakın bağlantı,
  düzleme "döndürülmüş" olarak çizilir. Kesit bir birleşimin bir deliğinden geçince öteki levhadaki delikleri de
  çizilir. **Cep vidası** (eğik delik) cep deliği, vida başı ve yan levhaya giren gövdesiyle; **açılı çektirme** iç
  köşede L gövdesiyle ve iki levhadaki vidalarıyla çizilir. Vidalar levhalardan sonra çizilir, yanındaki levhanın
  taraması vidanın üstünü örtmez.
- Bilinenler: proje kesiti yoktur (her görünüş bir dolabındır); menteşe gövdesi ve çekmece rayları çizilmez (yalnız
  delikleri); dolaba bağlı ayrı nesneler (bağlı parçalar, tuval parçaları) görünüşlere girmez; görünüşlere ölçüler
  kendiliğinden konmaz (**Ölçü** ve **Toplam ölçüler** ile siz koyarsınız; kesitten alınan detayda ölçü zincirleri
  vardır).

### Patlatılmış görünüm PDF

**Patlatılmış görünüm** sekmesindeki PDF'te her dolap bir sayfa alır: dolap parçalarına ayrılmış, her parçada numaralı
bir balon, sağda parça listesi, altta montaj sırası. Çekmeceler dolabın sayfasında tek parça gibi durur: her
çekmecenin klapası ve kutusu birlikte tek bir balon (**Ç1**, **Ç2**…) ve listede tek satır alır. Delikleri o sayfada
çizilmez. Her çekmece çeşidi dolabın sayfasından sonra kendi sayfasında gelir: yanları, iç önü, arkası, tabanı ve
klapası birbirinden ayrılmış, aynı parça numaralarıyla, delikleriyle ve kendi montaj sırasıyla. Kutusu aynı olan
çekmeceler tek sayfada toplanır (ör. "Çekmece 1, Çekmece 3 (2 adet, aynı)").

Kavisli levha yayı ve uzantısıyla; kavise göre kesilmiş tablalar, raflar, kapaklar, iç kaplama ve destek kavisleri
kendi biçimleriyle çizilir (sekmede, PDF'te ve 3B'deki canlı görünümde).

### Montaj kılavuzu

**Montaj kılavuzu** sekmesi (Patlatılmış görünüm'den sonra) müşteriye ya da montajcıya verilecek adım adım bir
kılavuz yapar. Solda kılavuzun özeti (adım sayısı, kaç kişi ve neden, aletler) ve sayfaları (Kapak, Parça, her adım;
çekmece adımları Ç1, Ç2 …), sağda seçilen sayfanın ya da adımın PDF'teki çizimiyle önizlemesi durur. **Bu dolap /
Tüm proje** seçilir; **Montaj kılavuzu PDF** A4 dikey bir belge yazar.

- Sıra aşağıdan yukarıdır: baza (ya da ayaklar alt tablayla), alt tabla, yanlar, orta dikmeler, sabit raflar, üst
  tabla (kanala giren arkalık üst tabladan önce), arkalık (gönye kontrolüyle), dolgu ve dekor paneller, hareketli
  raflar, çekmeceler, kapaklar, kulplar; en son terazi ve duvara sabitleme (uzun ve asma dolaplar).
- **Çekmeceler ayrı kurulur**: aynı kutudaki çekmeceler bir gruptur; her grup için kutu, raylar, ön (her çekmece için
  sayılarla), sonra ana sırada "çekmeceleri yerlerine sürün" adımı.
- Her adımda büyük bir numara, ne yapılacağı ve parça numaraları (parça listesindeki) vardır. Resimde **o adımda
  takılan parçalar turuncu**dur ve yerinden biraz uzakta, yerine giden okla durur; önce takılanlar kendi rengindedir.
  O adımdaki birleşimlerin delikleri renkleriyle, bir birleşim **büyüteçle yakın çekim** olarak (yanında bağlantı
  elemanının resmi) çizilir. Sağda bu adımın vidaları ve bağlantı elemanları (resim × adet, ad) ve aletler
  (tornavida, akülü vidalama, alyan, çekiç, lastik tokmak, şerit metre, su terazisi) durur.
- Bağlantı elemanlarının adetleri aksesuar listesinden gelir ve birleşimi yapan adıma dağıtılır (adımların toplamı
  listeyle aynıdır).
- **Kişi sayısı**: 1800 mm'den uzun ya da 20 kg'dan ağır parça ve 1500 mm / 25 kg'ı aşan gövdeyi çevirmek 2 kişi;
  2600 mm / 45 kg (gövde 2200 mm / 60 kg) üstü 3 kişi ister. Adımda kişi simgeleri ve gerekçesi, kapakta en çoğu
  yazar.
- **Kapak**: "Montaj kılavuzu", modül adı, kod, proje, ölçü, parça sayısı ve yaklaşık ağırlık, bitmiş dolabın resmi ve
  **Gerekenler** (kişi, aletler, bütün vida ve bağlantı elemanları resimleriyle). İkinci sayfa parça listesi ve
  başlamadan önce öğütlerdir (parçaları kontrol edin, yumuşak zemin, vidaları fazla sıkmayın, duvara sabitleyin).
- **Kendi notunuz**: sayfa listesinin altında **Bu sayfaya notunuz** kutusu ve **Notu kaydet** düğmesi vardır. Listede
  kapağı, parça listesini ya da bir adımı seçip notunuzu yazın (ör. "Kapakları takmadan önce menteşeleri kontrol
  edin."). Not proje dosyasında saklanır ve PDF'te o sayfada açık sarı bir kartta basılır; kutuyu boşaltıp kaydetmek
  notu kaldırır. Yapay zekâ ajanı da `assembly_note` ile not yazabilir.

### Paketleme

**Freeniture ▸ Çıktılar** menüsündeki **Paketleme** komutu **Paketleme** sekmesini (Aksesuar'dan sonra) açar. Levhalar yatık, katlar hâlinde paketlenir; her kat kesim planı gibi doldurulur, en büyük levha altta,
kapaklar ve cam en üstte durur; her levha dış hacmi en az büyütecek yere konur. Aynı girdi hep aynı sonucu verir.

Sekme dört penceredir, hepsi aynı ekranda: **sol üstte** seçimler, **sağ üstte** paket (**3B** / **Kutu açınımı**),
**sol altta** paketler (özet, arkalık bölme önerileri, paket tablosu), **sağ altta** paketin içi. Pencereler
arasındaki çizgiler sürüklenebilir.

Seçimler dört adımdır, sekme gibi yan yana: **1. Ne**, **2. Nasıl**, **3. Birlikte**, **4. Kutu**; her birinin altında
seçtiğiniz yazar ve açık adım hatırlanır. Altta **Levhaları paketle**, **Paketleme listesi CSV** ve **Kutu açınımları
DXF** düğmeleri durur. Bir kez paketledikten sonra her seçim değişikliğinde kendiliğinden yeniden paketler.

- **1. Ne paketlensin?**: **Tüm proje** ya da **Seçili dolap**; **Levhalar döndürülebilir**.
- **2. Nasıl?**: **Yöntem** dört resimli karodur, iki sırada (uzun adları ipucunda): **Tek kutu** (tek kutu, en
  düşük hacim; varsayılan: bütün levhalar tek kutuya; kutu en büyük levhanın tabanıyla ve iki levhanın yan yana ya
  da uç uca sığdığı daha geniş / uzun tabanlarla denenir, en küçük hacimli seçilir), **Sayıyla** (benim verdiğim
  sayıda kutu: "hepsini 2 kutuya sığdır" gibi; parçalar o kadar kutuya en az toplam hacimle dağıtılır; parça
  sayısından fazla kutu istenirse not düşülür), **Sınırlara göre** (paket sınırlarına göre: bir paketin en çok
  uzunluğu, eni, yüksekliği ve ağırlığı; **Her dolap kendi paketlerinde**, **Kapaklar ayrı paketlerde**) ya da
  **Ağırlığa göre** ("Ağırlığın izin verdiği kadar az kutu"). Ağırlığa göre seçilince yanındaki **Kutu başına en
  çok … kg** alanına sınırı yazın: kutu sayısı ağırlığın izin verdiği kadar az, toplam hacim en küçük olur; ölçü
  sınırı yoktur (yalnız dolgu). Sınırdan ağır bir levha "paketlenemedi" listesine nedeniyle düşer; birlikte
  paketlenecek gruplar yine kendi kutusuna girer. Yalnız seçilen yöntemin ayarları görünür; **Çevresindeki dolgu**
  her zaman görünür.
- **3. Birlikte kutulananlar**: **Birlikte kutulanacak parçaları seç…** ile aranabilir, dolaplara göre gruplu bir
  listeden parçalar işaretlenir; grup kendi kutusuna (paket sınırlarında kendi paketlerine) girer. Gruplar "Birlikte
  1: 4 parça ✕" düğmeleriyle görünür, tıklayınca kalkar; proje koduna göre saklanır.
- **4. Kutu**: FEFCO kutu tipi resimli düğmelerle: **0201** (standart oluklu kutu, kapaklar ortada birleşir),
  **0202** (bindirmeli kapaklar, bindirme mm), **0203** (tam bindirmeli kapaklar); dalga E, B, C, EB, BC; **Kapanış**
  karoları **En az karton** (varsayılan), **Üstte** ya da **Uçtan**; **Barkod ve karekod**. Karton kalınlığı (dalgadan gelir, elle de
  yazılır), tutkal kanadı (35 mm), bindirme, kutucunun yapabildiği en uzun açınım (aşılırsa uyarı) ve m² fiyatı
  **Ayrıntılar** altındadır. Geniş pencerede **Nasıl** ve **Kutu** adımları iki yarım yan yana, dar pencerede alt
  alta durur.

Sonuçlar:

- Paket listesi: her paketin dış ölçüsü, ağırlığı, levha sayısı, doluluğu ve kutu açınımı; seçilen paketin içi alttan
  üste. Hiçbir pakete sığmayan levha nedeniyle yazılır. **Paketleme listesi CSV** çıktı klasörüne yazılır.
- **3B**: seçilen paket levhalar yatık, katlar patlatılmış görünüş gibi ayrık görünür (kaydırıcı "Paketli"den "Katlar
  ayrık"a açar); her levhanın numarası listedeki sırasıdır (alttan üste konuş sırası), kapaklar mavidir; listeden ya
  da resimden seçilen levha turuncu olur. **Yukarıdan / Aşağıdan**: paket ters çevrilmiş gibi alttan görünür.
- **Kutu açınımı**: seçili paketin açınımı (kesim kırmızı, büküm mavi kesik çizgi, etiketin yeri), altında açınım
  ölçüsü ve m². Kutunun iç ölçüsü paketin dış ölçüsüdür (levhalar ve dolgu). Paneller büküm hattından büküm hattına
  ölçülür: iç ölçü + karton kalınlığı, derinlik + 2 kalınlık; 0201'de kapak panel eninin yarısıdır. Kalıp yaptırmadan
  önce payları kutucuyla doğrulayın (DXF'teki not da bunu söyler).
- **Kutu açınımları DXF**: o anki planın her kutusu için çıktı klasöründe `kutu_acinimlari/<kod>.dxf`. Katmanlar: CUT
  (kesim), CREASE (büküm, kesik çizgi), PRINT (baskı), NOTE (açınımın altındaki bilgi).
- Etiket ilk uzun panelin ortasındadır: kutu kodu (proje kodu-K01, K02 …), "Koli 1/3", iç ölçü, ağırlık, dolaplar;
  kod Code 128 barkod, kutu bilgileri (kod, proje, koli no, ölçü, ağırlık, parça sayısı, dolaplar) QR kod olarak
  basılır. Panel okunur bir kod için çok küçükse o kod çizilmez ve mesaj söyler.
- **Arkalık bölme önerisi**: tek parça arkalık dolabın öbür levhalarından büyükse ve bölünce paket en az %3
  küçülüyorsa (ya da bir paket azalıyorsa) özetin altında bir öneri satırı çıkar: hangi dolap, nasıl bölünsün (orta
  dikmelerden, 2–4 eşit parça yan yana, 2–3 eşit parça üst üste), hacim önce / sonra, kaç birleştirme profili.
  **Arkalığı böyle böl** dolaba uygular (tek Geri al adımı) ve yeniden paketler. Kendi bölmeniz olan arkalığa öneri
  yapılmaz.
- Henüz yok: karton ve köşe koruyucunun ağırlığı (ağırlık sınırını biraz düşük tutun), menteşe ve ray gibi donanımın
  paketlenmesi, iki parçalı ve teleskop kutular (FEFCO 03), katlanan kutular (FEFCO 04).

### Üretim raporu PDF

**Üretim** sekmesinde **Proje dosyaları** bölümündeki **Üretim raporu PDF** düğmesine basın (STEP ve JSON da oradadır). Dolap listesi, kesim listesi, bant, delik özeti, aksesuar,
levha planı ve malzeme maliyeti tek bir dosyada olur.

### Üretime gönder

**Üretime gönder…** (araç çubuğunda, **Freeniture ▸ Çıktılar** menüsünde ve **Çizimler ve listeler**'in üstünde)
atölyenin ihtiyaç duyduğu her dosyayı tek bir yeni klasöre yazar. Açılan pencerede girecekleri işaretlersiniz; her
satırın altında ne olduğu yazar ve işaretleriniz hatırlanır (**Hepsini işaretle**, **Hiçbirini işaretleme**):

- Çizim PDF (parça sayfalarıyla), Montaj kılavuzu PDF, Patlatılmış görünüş PDF, Üretim raporu PDF, Kesim listesi CSV,
  Levha planı PDF, Bantlama listesi CSV, Etiket PDF, Delik planı PDF, Delik listesi CSV, **CNC programları** (Delikler
  sekmesinde işaretli biçimlerde), **Levha programları ve levha sayfaları**, Montaj resmi PDF, Teklif PDF (sıradaki
  teklif numarasını alır), 3B model (STEP) ve proje verisi (JSON).
- **Bütün proje** (varsayılan) ya da **Seçili dolap**; klasörün açılacağı yer.

Dosyalar iş sırasıyla numaralanır (01_teknik_cizim.pdf, 02_montaj_kilavuzu.pdf …); programlar `CNC/` klasöründedir. O an
yapılamayan bir çıktı nedenini söyler (ör. montaj resmi için "oda gerekir (Oda sekmesi)"). Sekmelerdeki seçimleriniz
değişmez.

### Render: fotoğraf gibi bir resim

Müşteriye göstermek için tasarımın fotoğraf gibi bir resmini alabilirsiniz. Resmi bilgisayarınızdaki **Blender**
çizer (4.2 ya da yenisi; ücretsizdir, blender.org'dan indirin). Blender arka planda çalışır; bu sırada FreeCAD'i
kullanmaya devam edebilirsiniz.

- **Hızlı yol**: **Komut bul…**'da (**Ctrl+Shift+P**) "render" yazıp **Enter**'a basın. Render sekmesindeki son
  seçimlerle hemen başlar. (Render düğmesi menüden ve araç çubuğundan kalktı.)
- **Çizimler ve listeler ▸ Render** sekmesinde **Işık**, **Kamera** ve **Kalite** seçilir; **Render**, **Vazgeç**,
  **Klasörü aç** ve **Render ayarları…** düğmeleri vardır. İlerleme çubuğu kaçıncı örnekte olduğunu, altındaki alan
  çizilen resmi gösterir.
- **Işık**: **Stüdyo** (köşesiz gri fon, yumuşak stüdyo ışığı; katalog resmi gibi), **Gün ışığı** (odanın duvarları ya
  da arkada bir duvar, parke zemin, gökyüzü ve güneş), **Akşam** (sıcak tavan ışıkları, üst dolapların altında LED
  şerit). Işığın gücü mobilyanın boyuna göre kendiliğinden ayarlanır.
- **Kamera**: **3B görünümdeki gibi** (perspektif görünümde aynen; paralel görünümde aynı yönden çerçevelenir),
  **Önden**, **3/4 soldan**, **3/4 sağdan**, **İki noktalı perspektif** (dikmeler dik kalır), **Yukarıdan** ya da
  **Birkaç açı** (önden ve iki yandan, tek seferde üç resim). Kamera ile mobilya arasında kalan oda duvarları resimde
  gösterilmez.
- **Kalite**: **Taslak** (960 piksel, birkaç saniye), **Normal** (1600 piksel; orta bir ekran kartında 20 saniye
  kadar), **Yüksek** (2560 piksel). Ekran kartı çizemezse kendiliğinden işlemciye geçer.
- Resimler çıktı klasöründe `Render/<proje adı>/` altına PNG olarak kaydedilir (tarih_saat_açı.png).

**Render ayarları…** (**Freeniture ▸ Ayarlar** menüsünde, ayrıca ⚙ ayarlar merkezinde **Render** kategorisi):

- Blender'ın yolu. Boş bırakırsanız Program Files, İndirilenler, Masaüstü gibi yerlerde kendisi arar ve bulduğu
  sürümü yazar.
- Varsayılan ışık, kamera ve kalite; **Render'ı yapan** (ekran kartı ya da işlemci).
- **Projenin son render'ını teklife koy**: teklif PDF'inde 3B görünüm yerine projenin son render'ı durur.
- **Her resmin yanına bir Blender dosyası (.blend) da kaydet**: Blender'da açıp üzerinde çalışmak için.
- **Her malzemenin görünümü** tablosu: her malzemenin render'da neye benzeyeceği. Freeniture önce kendisi bulur
  (aşağıya bakın); yanlışsa listeden başka bir görünüm seçin. Görünümler: beyaz mat ve parlak, krem, açık gri,
  antrasit (mat ve parlak), siyah, adaçayı yeşili, lacivert, meşe, açık dişbudak, gri meşe, koyu meşe, ceviz, kiraz,
  kontrplak, OSB, açık ve koyu kuvars, fırçalanmış çelik, krom, siyah metal, pirinç, cam.

Bir malzemenin görünümü şu sırayla bulunur:

1. Render ayarlarında o malzeme için elle seçtiğiniz görünüm.
2. Malzemenin **dekor fotoğrafı** (en gerçekçisi; aşağıda "Levha stoku ve malzemeler").
3. Malzemenin rengi: lifli (desenli) malzemede en yakın ahşap fotoğrafı tam bu renge boyanır, lifsiz malzemede düz
   renk olur; adında Lake, Parlak ya da Gloss geçerse parlak cila verilir.
4. Malzemenin adından tahmin: "ceviz" ceviz, "lake" ya da "gloss" parlak beyaz, "meşe" meşe, "antrasit" antrasit,
   "mermer", "granit" ya da "kuvars" kuvars…

Ahşap desenler levhanın lif yönündedir; bantsız kenarlarda yonganın içi görünür; her kenar 1 mm yuvarlatılır.
Ayaklar ve kulplar kendi renginde çizilir. Renkler gerçeğe yakın çıkar (ceviz kahve, antrasit koyu kalır). Dokular
Poly Haven'dandır (CC0; kaynaklar `mobilya/data/render/CREDITS.md` dosyasında).

### Teklif

1. **Maliyet** sekmesini açın.
2. **Birim fiyat** hücresine çift tıklayın ve kendi fiyatınızı yazın.
3. **Fiyatları kaydet**'e basın. Fiyatlar yalnız bu bilgisayarda saklanır.
   Her kalemin başında bir **Dahil** tiki vardır: tiki kaldırılan kalem toplama, teklife (malzeme payı), üretim
   raporuna ("dahil değil") ve proje JSON'una girmez; seçim proje koduna göre saklanır. **Ambalaj** kalemi kutuların
   maliyetidir: paketleme sekmesindeki ayarlarla bütün proje paketlenir, bütün açınımların m²'si dalganın m² fiyatıyla
   çarpılır (fiyat paketlemenin **Ayrıntılar**'ından ya da burada birim fiyata çift tıklanarak girilir).
4. **İşçilik ve teklif** tablosunda **Saat ücreti**'ne çift tıklayıp kendi ücretinizi yazın.
5. **Genel gider**, **Kâr**, **KDV** ve **Geçerlilik**'i ayarlayın (geçerlilik süresi KDV'nin yanındaki kutudadır).
6. **Müşteri** kutusuna müşterinin adını yazın.
7. İlk teklifte **Firma ve koşullar…**'a basın (aşağıda). Bunlar saklanır ve her teklife basılır.
8. Teklifte 3B bir resim istiyorsanız **Teklif PDF**'in yanındaki **3B görsel**'i işaretli bırakın.
9. **Teklif PDF**'e basın. Teklife bir numara verilir (örneğin T-2026-0001).

![Maliyet ve teklif](guide/12_cost_quote.png)

**Firma ve koşullar…** bir pencere açar:

- Solda **Firmanız**: **Logo** (PNG ya da JPG; Freeniture'ın kendi klasörüne kopyalanır; logo yoksa etiket
  logosu önerilir), firma adı, adres, telefon, e-posta, web, vergi dairesi ve numarası, banka, IBAN.
- Sağda her teklife yazılan **Teklif koşulları**: peşinat (%), ödeme, teslim süresi, garanti, fiyata dahil olanlar,
  fiyata dahil olmayanlar, diğer koşullar. **Standart koşullar** önerilen metinleri geri getirir (sizin "diğer
  koşullar"ınız kalır).
- Eski sürümde serbest metin olarak yazdığınız firma bilgisi ve "Ödeme ve teslim" metni kendiliğinden buraya taşınır.

**Teklif PDF'inde**: üstte logo ve firma bilgileri; teklif numarası, tarihi ve son geçerlilik tarihi; müşteri ve proje
kutusu; **3B görsel** (işaretliyse 3B görünüm izometrik çekilir, sonra görünüm eski hâline döner; render ayarı açıksa
projenin son render'ı); kalemler (dolabın türü, ölçüsü, kapak ve çekmece, raf, gövde, kulp); toplamlar ve KDV;
koşullar; notlar; "Teklifi veren" ve "Müşteri onayı" imza kutuları; sayfa numaraları.

> İpucu: **Maliyet dökümünü ekle** kendi dosyanız içindir: döküm ayrı bir sayfada çıkar. Müşteriye giden teklifte
> işaretlemeyin. Eski teklifler **Teklif geçmişi…**'nde durur; geçmişten açılan teklif, yapıldığı andaki firma
> bilgisi, koşullar ve resimle aynı belgeyi verir.

> İpucu: Atölyenizin süreleri Freeniture'ın tahmininden farklıysa **Zaman çizelgesi CSV**'yi kaydedin, işin
> gerçek dakikalarını **ölçülen_dk** sütununa yazın ve **Ölçülen süreler…** ile geri okuyun. **Dolap başına**
> işaretliyse her dolap ayrı satırdır; birkaç iş ölçülünce Freeniture çekmeceli, köşe, üst dolap gibi türler ve
> malzemeler için de ayrı çarpan önerir. Yalnız işaretlediğiniz çarpanlar kullanılır.

### Tedarikçinizin menteşe ve rayları, levhalarınız, inç

Bir üretici seçene kadar Freeniture yaygın bir Ø35 menteşe ve bilyalı ray için deler:

1. **4. Kapak ve çekmeceler** adımında, **Menteşeler** altında bir **Menteşe sistemi** seçin (örn. *Blum CLIP top BLUMOTION
   110° INSERTA*). Altındaki satır, Freeniture'ın kapaklarınız için seçtiği ürün kodunu, kap kenar mesafesini ve
   montaj tabanını gösterir.
2. Aynı adımda, **Çekmece rayları** altında **Ray tipi**'ni ve bir **Çekmece rayı sistemi** seçin (örn. *Blum TANDEM
   plus BLUMOTION 560H*). Gizli raylarda çekmece kutusu üreticinin kataloğundaki gibi daralır ve kısalır. Ray delikleri de kataloğa göre
   delinir: gövde vidaları kataloğun her anma boyu için verdiği yerlerde ve yükseklikte (Blum, Hettich, Grass),
   arka kanca deliği çekmece yanının ucunda (Blum, Samet) ya da çekmece arkalığında (Hettich, Grass); Samet SO
   Class'ın gövde ve çekmece yanı delikleri katalog tablosundan. Kataloğun yükseklik vermediği yerde (Samet
   Smartfull) gövde delinmez, notlarda üreticinin şablonu önerilir; her sistemin notu değerlerin hangi sayfadan
   geldiğini yazar.
3. **✓ Değişiklikleri uygula**'ya basın. **Aksesuar** sekmesi ürün kodlarını listeler; fiyatlarını bir kez
   **Maliyet** sekmesine yazın.

**Aksesuar ve kataloglar…** (**Freeniture ▸ Ayarlar** menüsü ya da **Aksesuar** sekmesindeki düğme):

- **Aksesuar**: her sistem, değerlerinin alındığı katalogla. **Yeni dolaplar için menteşe/ray** her zamanki
  tedarikçinizi ayarlar (aynı seçim **⚙ ▸ Aksesuar ve kataloglar** sayfasında da vardır); **Projenin tüm dolaplarında kullan** hepsini tek Geri al adımında değiştirir.
  **Kütüphane dosyası içe aktar…** bir tedarikçinin dosyasını ekler; elinizdeki hiçbir şey sormadan değişmez.
- **Malzemeler**: Kastamonu, AGT, Yıldız Entegre ve Starwood levhalarını gerçek levha ölçüleriyle eklemek için
  **Türkiye**'yi işaretleyin. Fiyatlar sizindir.
- **Birimler**: milimetre ya da inç (23 5/8″ veya 23.625″). Her zaman başka bir birim yazabilirsiniz: `600 mm`,
  `23 5/8`. Delikler ve CNC dosyaları hep mm kalır.

> İpucu: değerler üreticilerin herkese açık kataloglarındandır; yeni bir sistemi bütün bir mutfaktan önce bir kez
> gerçek bir menteşe ya da rayla karşılaştırın.

---

### Delikler ve bağlantılar

**Freeniture ▸ Delikler ve bağlantılar** menüsü delik ve bağlantı işlerini bir arada tutar:

- **Dolabın bağlantı ve delikleri…**: seçili dolabın formunda **7. Bağlantı ve delikler** adımını açar (gövde
  bağlantısı, kavela ve minifix ölçüsü, delik şablonu).
- **Delik şablonları…**, **Bağlantı elemanları…** ve **Üretim kuralları…** (aşağıda).
- **3B modelde delikler**: tek bir açık / kapalı düğme (eskiden **Delikleri del** ve **Delikleri kaldır**); basılı
  görünüşü durumunu gösterir, proje açılınca da. Açıkken her dolabın her deliği 3B modele delinir (model yavaşlar;
  STEP dosyası da delikli olur); kapalıyken model deliksizdir (daha hızlı). Her basış tek **Geri al** adımıdır;
  Tasarım araç çubuğunda da vardır. Delik planı, delik listesi ve CNC programları bundan etkilenmez; onlarda bütün
  delikler hep vardır.

**7. Bağlantı ve delikler** adımında **Gövde bağlantısı** yedi resimli karoyla seçilir (uzun adları ipucunda):
**Minifix** (Minifix + kavela), **Konfirmat** (Konfirmat vida), **Kavela** (Kavela + tutkal), **Cep vidası**,
**Açılı** (Açılı çektirme), **Cabineo** (Lamello Cabineo) ya da **Kendi** (Kendi bağlantı elemanım, aşağıda). Seçilen
bağlantıya göre altında satırlar görünür:

- **Kavela (Ø×boy)**: 8×30 (varsayılan; eski projeler aynı kalır), 8×35, 8×40, 10×35, 10×40. Yüz deliği 12 mm (40'lık
  kavelada 15 mm) derindir, kenar deliği kavelanın kalanı kadar.
- **Minifix**: Ø15 · 34 mm (uzun cıvata, varsayılan), Ø15 · 24 mm (kısa cıvata, dar levhalar için), Ø12 · 24 mm
  (Minifix 12, 12 mm'den kalın levhalar için). Bağlı parça (**Birleştirmeler** adımı) da aynı ölçüleri seçer.

**Açılı çektirme** her iç köşeye iki parçalı bir köşe bağlantı parçası koyar. Seçilince altında **Açılı çektirme**
satırı iki küçük karoyla çıkar: **Plastik** ya da **Zamak** (metal). Çektirmenin her parçası kendi levhasına iki vidayla tutturulur; ortadaki
cıvata iki parçayı birbirine çeker, onun için delik açılmaz. Vida delikleri üreticinin çizimine göredir (Ø2,5×10
pilot):

| Tip | Birleşen levha (alt, üst, raf) | Yan dikme |
| --- | --- | --- |
| Plastik | 24,6 mm arayla, yan dikmenin yüzünden 15,29 mm | 22 mm arayla, birleşen levhanın yüzünden 18 mm |
| Zamak | 24,1 mm arayla, 15,1 mm | 24,2 mm arayla, 17,2 mm |

Aksesuar listesinde "Açılı çektirme, plastik/zamak (iki parça, birleştirme cıvatasıyla)" ve çektirme başına 4 adet
**Sunta vidası 3,5×16** çıkar. Delik şablonlarında ve üretim kurallarında da seçilebilir.

**Pilot delikler isteğe bağlıdır** (açılı çektirme vidaları ve menteşe kabı vidaları): delik planında kesik çizgiyle
çizilir. Sunta vidası deliksiz de tutar; CNC'de delinirse parçanın yeri işaretlenmiş olur. Başka bir delikle
çakışan pilot atlanır ve "yerinde delin" notu düşer.

**Lamello Cabineo** seçilince iki satır açılır:

- **Lamello Cabineo** çeşidi: **Cabineo 8** (8 mm vida; karşı levha en az 9 mm), **Cabineo 12** (12 mm vida; karşı
  levha en az 13 mm; en sağlamı), **Cabineo 8 M6 (dişli burçlu)** (pirinç M6 burca giren metrik vida, sık sökülüp
  takılan işler için; burç levhanın kalınlığına göre seçilir: 14–16 mm'de 12,3 mm, 17–25 mm'de 15,3 mm burç) ya da
  **Cabineo X** (açık gövdeli; karşı levha 13 mm ve kalınsa 12 mm, değilse 8 mm vidayla).
- **Cabineo rengi**: renk örnekli iki küçük karo, **Beyaz** ya da **Siyah** (bağlantı ve kapak ürün kodları buna
  göre).

Delikler Lamello'nun kullanım kılavuzuna göredir (Art. 986320VS, "on the surface", seçenek 1):

- Birleşen levhanın yüzünde, 11,2 mm aralıklı, 11 mm derin üç Ø15 delikten bir **cep**: delik merkezleri levhanın
  ucundan 3,6 / 14,8 / 26 mm içeride. İlk delik bu yüzden levhanın ucuna taşar ve uçta yarım daire gibi açık kalır.
  Cabineo buraya bastırılır; kenar deliği yoktur.
- Ø15 matkap yoksa CNC programı cebi parmak frezeyle açar; uçtaki delikte freze levhanın dışına (boşluğa) taşar.
  Bu bilerek böyledir.
- Karşı levhada cebin yüzünün 5 mm altında vida deliği: Ø5 × 8 ya da 12 mm; M6'da burç için Ø8 × 13,5 ya da 16,5 mm.
- Cep, minifix gövdesinin gideceği yüze açılır; **Bu parça**'daki **⇅ Delikleri diğer yüze del** Cabineo ceplerini
  de çevirir.
- Bağlantılar arası en çok 300 mm. Levha ince olursa (cep için 12 mm, vida için çeşidin en azı) delik planı uyarır.
- Aksesuar listesi: Cabineo (500'lük paket ürün kodu), M6 burçlar ya da Cabineo X vidaları, Cabineo kapakları
  (isteğe bağlı), Lamello ürün kodlarıyla.
- Henüz yok: "yüzeyle aynı hizada" ve "gömme kapaklı" işleme seçenekleri, Cabineo X'in raf taşıyıcısı olarak
  kullanımı.

Tek bir levhanın bağlantısı ya da yuvalarının hangi yüze delineceği **Bu parça** sayfasından değişir
(**Bu levhanın bağlantısı**, **⇅ Delikleri diğer yüze del**; yukarıda "Bir parçayı değiştirmek").

Rafların neyin üzerinde durduğu (pim, Rafix, gizli taşıyıcı ya da sabit) bu adımda değil, **3. Raf ve dikmeler**
adımında seçilir (yukarıda "Raflar neyin üzerinde").

### Delik şablonları: kaç vida, baştan ve sondan kaç mm

Gövde birleşimlerinin (alt, üst ve sabit rafın yanlara, ara dikmenin alta ve üste bağlandığı yerler) kaç bağlantı
alacağını ve ilk ile son bağlantının uçlardan ne kadar içeride olacağını kendi şablonlarınızla yönetirsiniz.
**Freeniture ▸ Delikler ve bağlantılar ▸ Delik şablonları…** ya da dolap formunun **7. Bağlantı ve delikler** adımında
**Delik şablonu** satırının yanındaki **Şablonlar…** pencereyi açar.

Pencerenin solunda yalnız şablonların adları vardır. En üstte **Freeniture şablonu** durur: programın kendi kuralı
(ilk ve son bağlantı uçlardan 50 mm içeride, diğerleri en çok minifixte 600, konfirmatta 250, kavelada 150 mm arayla).
Onu değiştiremezsiniz; **Kopyala** ile size ait bir kopyasını yaparsınız. Altında atölyenizin şablonları durur.
Program ilk kurulumda yalnız **Kullanıcı şablonu**'nu getirir; **＋ Yeni** ya da **Kopyala** ile istediğiniz kadar
şablon eklersiniz.

Sağda şablonun **Ad**'ı ve **Bağlantı** listesi var: **Minifix + kavela**, **Konfirmat vida**, **Kavela + tutkal**,
**Cep vidası**, **Köşebent**, **Raf pimi** ve atölyenizin kendi bağlantı elemanları. Seçtiğiniz bağlantının kuralı
altında bir tabloyla yazılır:

- **Başlangıç – Bitiş – Adet** satırları: "0 mm – 400 mm: 2", "400 mm – 800 mm: 3"… İstediğiniz kadar ara aralık
  ekleyin (**＋ Aralık ekle**); son satır "800 mm **ve daha uzun**: 4" gibidir. Her aralık bir öncekinin bittiği yerden
  başlar. Uzunluk birleşimin boyudur: altın, üstün ya da sabit rafın derinliği, ara dikmenin yüksekliği.
- Altında ilk bağlantının baştan (ön kenardan), sonuncusunun sondan (arka kenardan) uzaklığı; minifixte **Her
  minifix'in yanına bir kavela**.
- **Raf pimi** kuralında uzunluk rafın derinliğidir: kaç sıra pim, ilk pim rafın önünden, son pim arkasından kaç mm.

Şablon dolabın bağlantı türünü değiştirmez. Dolap hangi bağlantıyla birleşiyorsa (7. adımdaki gövde bağlantısı ya da
parçanın kendi bağlantısı), şablonun o bağlantı için kuralı uygulanır. Şablonda kuralı olmayan bir bağlantı
"(Freeniture'ın kuralı)" diye görünür ve programın kuralıyla delinir.

Pencerenin altında seçili dolabın birleşimleri, bu şablonla delikleriyle çizilir. Değişiklikleri **Şablonları kaydet**
ile saklarsınız. **Seçili dolaba ata** ya da **Bütün dolaplara ata** şablonun bir kopyasını dolaplara yazar; Düzen ▸
Geri al hepsini birden geri alır. Dolabı programın kuralına döndürmek için ona **Freeniture şablonu**'nu atayın.

Dolap formundaki **Delik şablonu** listesinden de şablon seçilir: ilk seçenek **Freeniture şablonu**'dur. Altında
seçilen şablonun dolabın bağlantısı (ve raf pimi) için kuralı yazar; **✓ Değişiklikleri uygula** ile dolaba geçer.
Bir dolap kendi kopyasını taşır: şablonu sonradan değiştirmek o dolabı değiştirmez, yeniden atarsınız.

Eski delik şablonu dosyaları okunur: her eski şablon kendi bağlantısının kuralı olarak kalır, listenin başına
Kullanıcı şablonu eklenir.

Daha ayrıntılı kurallar için (kapak yüksekliğine göre menteşe sayısı, birleşim türüne göre en az bağlantı)
**Freeniture ▸ Delikler ve bağlantılar ▸ Üretim kuralları…** var; bir üretim kuralının istediği en az bağlantı sayısı şablondan fazlaysa o geçerlidir.

### Kendi bağlantı elemanınız

Atölyenizin kullandığı, listede olmayan bir gövde bağlantı elemanını bir adedinin açtığı deliklerle tarif
edebilirsiniz. **Freeniture ▸ Delikler ve bağlantılar ▸ Bağlantı elemanları…** ya da formun **7. Bağlantı ve
delikler** adımındaki **Bağlantı elemanları…** düğmesi pencereyi açar.

- Listenin başında Freeniture'ın kendi elemanları kilitli durur (Minifix + kavela, Kavela + tutkal, Konfirmat vida,
  Cabineo 8, 12, 8 M6 ve X); program bunları aynen böyle deler. Cabineo'ların delikleri ve Lamello ürün kodları
  (beyaz; siyahların kodu notta) burada okunur. **Kopyala** ile başlangıç olarak kullanın ya da **Yeni bağlantı
  elemanı** açın; kopyalanan Cabineo yerleşik Cabineo ile aynı delikleri açar.
- Aynı çaplı ve derinlikli, birbirine geçen bir sıra yüz deliği **bir cep** sayılır: "üst üste biniyor" uyarısı
  verilmez, sıranın ilk deliği levhanın ucuna açılabilir. Tek başına uca taşan delik yine uyarılır. Hazır
  Cabineo'larda delik arkasında 1 mm et kalır (Lamello'nun değeri); kendi tarif ettiğiniz deliklerde 3 mm (tabloda
  değiştirilmez; kopyalanan delik kendi değerini korur).
- **Delikler**: her delik için **Nerede** (**Birleşen levha** yüzü, birleşen levhanın kenarı ya da **Karşı levha**
  yüzü), **Ø**, **Derinlik** (0 = boydan boya; kenarda olmaz), **Birleşimden** (yüzdeki delik için), **Ortadan kayma**
  (kenardaki ve karşı levhadaki delik için; + yüz tarafına), **Birleşim boyunca** (kavela gibi yandaki bir delik: +32
  birleşimin ortasına doğru) ve bir ad. Desen levhanın iki ucuna kendiliğinden yansıtılır.
- **Bir adedi**: elemanın parçaları (ad, adet, ürün kodu, fiyat). Aksesuar listesine ve fiyata girer; katalogdaki
  fiyat önce gelir.
- **Şablon yokken**: Freeniture'ın kuralı bu elemanın aralığı ve uçlardan uzaklığıyla uygulanır.
- **Birleşimin çizimi**: seçilen levha kalınlıklarıyla iki görünüş (**Birleşimin kesiti**; **Üstten, birleşen
  levhanın yüzünden**). Her delik kendi renginde ve numarasıyla çizilir. Altında sorunlar yazar: fazla derin, levhanın
  ucundan taşıyor, kenara sığmıyor, iki delik iç içe, karşı levhada delik yok.
- **Seçili dolapta kullan** / **Tüm dolaplarda kullan**: dolabın bağlantısı **Kendi bağlantı elemanım** olur ve
  dolap elemanın bir kopyasını saklar (tek **Geri al** adımı). Formda 7. adımda **Kendi** (Kendi bağlantı elemanım) seçilince
  altında hangi eleman olduğunu seçersiniz; **Bu parça** sayfasında tek bir levhanın bağlantısı olarak da seçilir.
  Delik şablonlarının **Bağlantı** listesinde de atölyenizin elemanları çıkar.
- CNC dosyalarında katman adı delik çapından ve derinliğinden, makine profiliyle kendiliğinden verilir.

### Kenar bantları

Kenar bantları **Malzeme yönetimi** penceresinin **Bantlar** sekmesindedir. Aynı sayfa **Freeniture ▸ Tasarım ▸ Kenar
bantları…** (ya da Tasarım araç çubuğundaki düğme) ve **Bu parça**'daki **Kenar bantları…** düğmesiyle kendi
penceresinde de açılır.

![Bantlar sekmesi](guide/58_edge_bands.png)

- Üstte **Bantlarım** rafı: her bant bir renk şeridi, adı ve kalınlık × en ile durur; ★ o kalınlığın varsayılan
  bandıdır (kendi bandı olmayan levhalarda o kalınlık için kullanılır).
- Altındaki satırda seçili bandın adı, rengi (**Renk…**), kalınlığı ve eni (seçin ya da yazın), metre fiyatı ve
  **Kalınlığının varsayılanı** durur. Değişiklik hemen saklanır; ayrıca kaydetmeniz gerekmez. Maliyet tablosu her
  bandı kendi fiyatıyla ayrı satırda gösterir.
- **＋ Yeni bant** seçili bandın kalınlık ve eninde yeni bir bant ekler; **Kaldır** bandı kaldırır (bu dolabın
  parçalarında kullanılan bant kaldırılmaz).
- Altta parçalar tablosu: parça, ölçü, **L1 L2 W1 W2** hücreleri (bantlı kenarda ✓ ve bandın renk şeridi; L1 görünen
  uzun kenar, L2 öbür uzun kenar, W1 ve W2 uçlar) ve bant. Bir kenar hücresine tıklamak o kenarı bantlar ya da bandı
  kaldırır. Seçili bant fırça gibidir: eklenen kenar onu alır; yalnız kenarı kaldırılan parça kendi bandını korur.
  Bir banda tıklamak seçili parçalara o bandı verir. **Aynı türdekileri seç** bütün rafları ya da bütün kapakları
  seçer.
- Sağda parçanın çizimi ve seçili bütün parçalar için **Dört kenar**, **Yalnız görünen kenar**, **Uzun kenarlar**,
  **Bantsız** düğmeleri.
- Değişiklikler sarı ve "●" ile işaretli bekler. **✓ Uygula (n parça)** hepsini tek Geri al adımıyla uygular,
  **Değişiklikleri geri al** bırakır; uygulanmamış değişiklikle kapatırsanız sorar. Projede birden çok dolap varsa
  üstte dolap seçilir. Kesim ölçüsü bandın kalınlığına göre düşülür.
- **3B görünüm:** bantlı kenarlar 3B modelde bandın renginde görünür (beyaz kapakta beyaz bant biraz koyu
  gösterilir ki fark edilsin). Bant rengini değiştirince model hemen yeni renge boyanır.

Siz değiştirmedikçe bantlar şu kurallarla verilir:

- Kapak ve klapalar dört kenarından bantlanır; arkalık bantsızdır.
- Üst tabla yanların üstündeyse tablanın ön kenarı ve iki ucu, yanların yalnız ön kenarı bantlanır. Üst tabla
  yanların arasındaysa tablanın yalnız ön kenarı, yanların ön ve üst kenarı bantlanır (tezgâh örtüyorsa üst kenar
  bantsız kalır). Önden taşan üst tablanın arka kenarı bantlanmaz.
- Üst (asılı) dolaplarda, yani yerden 300 mm ve daha yukarıdaki dolaplarda yanların alt kenarı da bantlanır. Dolabı
  yere indirirseniz bu bant kendiliğinden kalkar.

**Akıllı bantlama: görünen kenar bantlanır.** Bantlar sekmesinde (ve Kenar bantları penceresinde) çizimin altındaki
kutuda iki düğme var: **✨ Akıllı bantlama: bu dolap** ve **Projenin bütün dolapları**. Görünen her kenar bantlanır,
gizli kalan kenar bantsız bırakılır. Tek **Geri al** adımıdır (projede her dolap için bir adım). Bekleyen elle
değişiklik varsa önce uygulayın ya da geri alın.

- Her kenara dışarıdan, kenarın baktığı yönde bakılır. Önünde başka bir levha varsa (değerek ya da daha ileride)
  kenar gizlidir.
- Hareket eden parçalar ayrı düşünülür. Kapak ve klapa tek başına açılır: dört kenarı da görünür. Çekmece önü
  kutusuyla birlikte hareket eder ve kutunun ön kenarlarını örter; kutunun yalnız üst kenarları görünür. Gövdeyi
  (yanlar, tablalar, raflar, bölmeler, kuşaklar, süpürgelik) kapak ve çekmeceler örtmez: kapak arkasındaki rafın ön
  kenarı bantlanır.
- Oda: arkaya bakan kenar duvardadır. Bunu üç seçenekle söylersiniz: **Arka kenarlar: duvarda (arkalıksız dolapta
  görünür)**, **Arka kenarlar: hep duvarda** ya da **Arka kenarlar: görünür (ortada duran)**. Aşağı bakan kenar
  yalnız asma dolapta görünür (alt dolabın ve çekmece kutusunun altı görünmez); yere basan kenar hiç görünmez.
  Tezgâhlı dolapta en üstteki yukarı bakan kenar tezgâhın altında kalır. Kapakların alt kenarı her zaman bantlanır.
- Yan yana duran dolaplar (projede, 90°'nin katlarında dönmüş olabilir) birbirine değen kenarları gizler: iki
  dolabın üst tablalarının birleşen uçları bantlanmaz. 3 mm'den uzaktaki bir dolap hiçbir kenarı gizlemez.
- Bir kenarın en az 30 mm'si görünüyorsa bütün kenar bantlanır.
- Olduğu gibi kalanlar: 10 mm'den ince levhalar (arkalık, çekmece tabanı, çerçeveli kapağın tablası), çerçeveli
  kapağın kayıt ve çıtaları, satın alınan ve bükülen parçalar.
- Kural zaten öyle bantlıyorsa parça işaretlenmez. Bantları kuraldan farklı olan parça parçaya özel ayarla
  bantlanır. Bunun için iki yeni ayar da var: **Tek bant: sol ya da sağ uç** ve **Tek bant: alt ya da üst kenar**.
- Altta sonuç yazar: kaç levhada kaç kenar bantlandı, kaç gizli kenar bantsız kaldı, kaç parça değişti.
- Yukarıdaki kurallardan farkı: süpürgeliğin üst kenarı (alt tablanın altında) ve masa, sehpa, kitaplık kuşaklarının
  üst kenarı (tablanın altında) bantlanmaz; köşe dolabında yarısı örtülü kenarlar da bantlanır.

### Levha stoku ve malzemeler: renkler, artıklar ve barkodlar

**Freeniture ▸ Tasarım ▸ Levha stoku…** (ya da Tasarım araç çubuğundaki ve **Levha planı** sekmesindeki **Levha
stoku…** düğmesi) üç sekmeli bir pencere açar: **Stok**, **Malzemeler** ve **Parçaların malzemesi**.

**Malzemeler.** Her malzeme bir tür (Suntalam, MDF Lam, MDF Lake…) ve bir renktir (Beyaz, Antrasit, Ceviz…); adı
ikisinden gelir: "Suntalam Antrasit". Renk kutusuna tıklayıp 3B modelde hangi renkte görüneceğini seçin; desen kodu
(üreticinin kodu) ve desen yönü de burada. **＋ Yeni malzeme** yeni bir renk ya da tür ekler, **Malzemeleri kaydet**
saklar. Rengi olmayan malzeme ("Suntalam") modelde parça renklerinde kalır. Parçalar malzemeyi adıyla anar: bir
malzemenin adını değiştirmek parçalardaki adı değiştirmez. Tür ve renk birlikte bir malzemedir: kesim listesi, levha
planı ve fiyat "Suntalam Meşe"yi "Suntalam Beyaz"dan ayrı bir levha sayar.

Tabloda bir de **Tarama** sütunu vardır: malzemenin teknik resimdeki kesit taraması ("Otomatik: …" ya da elle
seçilir; yukarıda "Teknik resim: paftalar"). **Tarama dosyası (.pat)…** AutoCAD biçimindeki .pat tarama
dosyalarını alır; desenleri "Kendi: AD" olarak seçilebilir.

**Varsayılan katalog ve firma dekorları.** Programla gelen malzemeler düz renklerdir: Suntalam, MDF Lam ve MDF Lake ×
Beyaz, Krem, Kaşmir, Açık Gri, Gri, Antrasit, Siyah, Kahverengi (Suntalam ve MDF Lam'da genel Ceviz ve Meşe rengi
de); sade Suntalam, MDF, HDF, Kontrplak ve Laminat Tezgah. Bunlara ek olarak malzeme listesinde AGT, Kastamonu,
Starwood ve Yıldız'ın 781 dekoru vardır ("Kastamonu Evogloss P012 Soft Mat Mavi" gibi: firma, seri, kod, ad).

- Listede yazınca adın herhangi bir yerinde geçenler süzülür ("ceviz", "P012", "evogloss"). 3B'de dekorun rengi
  hemen gelir.
- Dekor resimleri programda yoktur: bir dekor kullanılınca (dolap uygulanınca arka planda, render öncesinde) resmi
  firmanın sitesinden bir kez indirilir ve veri klasörünüzde (`decors`) saklanır; render bu resmi doku olarak
  kullanır. İnternet yoksa renk kalır. **⚙ ▸ Malzemeler ve kenar bantları ▸ Üretici desenleri**'nde **Üreticilerin
  sitelerinden indir** kutusu (açık; kapatınca hiç bağlantı kurulmaz) ve interneti olmayan atölye için bir üretici
  seçip **Bütün fotoğraflarını indir** vardır.
- Dekorlar atölyenin kendi malzeme listesine yazılmaz; aynı adla kendi kaydınız varsa o geçerlidir. Ajan kelimeyle
  malzeme bulurken ("meşe rengi suntalam") yine atölyenin listesine bakar.
- Bilinenler: AGT'nin sitesindeki resimler küçüktür, renderda düşük çözünürlüklü görünebilir. Katalogda kalınlık ve
  fiyat yoktur: dekorlar formdaki kalınlıkla (18 mm gibi) kullanılır, fiyatı maliyet tablosuna siz girersiniz.

**Dekor fotoğrafı**: tablodaki **Dekor fotoğrafı** sütunu ve **Dekor fotoğrafı…** / **Fotoğrafı kaldır** düğmeleri.
Üreticinin desen resmini (.jpg ya da .png) seçin; Freeniture resmin levhada kaç mm'lik bir alanı gösterdiğini sorar.
Dosya veri klasörünüzdeki `decors` klasörüne kopyalanır. Render bu fotoğrafı kullanır; en gerçekçi sonuç budur
(yukarıda "Render").

**Stok.** Her levhanın ve artığın kendi kodu vardır (ST000012 gibi); etiketinde bu kod barkod olarak basılır.

- Üstte her malzeme türü için bir sekme (**Tümü**, **Suntalam (13)**, **MDF Lam (2)**…): Suntalam ile MDF Lam ayrı
  görünür. Aynı malzeme, renk, kalınlık ve ölçüdeki parçalar adediyle tek satırdır ("Suntalam Antrasit 18 · 2800 ×
  2100 · 4 levha"). **Her parça ayrı** işaretlenince her parça kendi koduyla ayrı satırdadır; malzeme, kalınlık,
  ölçü, yer ve not orada düzeltilir.
- **Stoğa ekle:** levha ya da artık, **Tür** ve **Renk** (listeden seçin ya da yeni bir renk yazın: kütüphanede yoksa
  kendiliğinden eklenir, rengini Malzemeler sekmesinde verirsiniz), kalınlık, boy (desen yönü), en, adet ve yer
  (örn. Raf A). Tam levhanın ölçüsü katalogdaki levhadan gelir; **Standart ölçü** listesi (Elle, standart ölçüler,
  kendi ölçüleriniz) boyu ve eni doldurur. Her levha ayrı kod alır; **Etiketler (PDF)…** seçilen parçaların barkodlu
  etiketlerini basar (Üretim sekmesindeki etiket düzeni kullanılır).
- **Barkod ya da kod:** barkod okuyucuyla etiketi okutun ya da kodu yazıp Enter'a basın (ST000012 yerine 12 yeterli).
  Parça seçilir; sağda nereden kesildiği, hangi işte kullanıldığı, ondan kalan artıklar ve tüm geçmişi görünür.
  Kullanılmış bir levha da bulunur: "şu levhanın artığı neredeydi?" sorusunun cevabı buradadır.
- **Hurdaya ayır** hasarlı parçayı stoktan düşer, **Rafa geri koy** yanlışlıkla düşüleni geri alır, **Sil** yanlış
  girilmiş kaydı kaldırır. Her değişiklik hemen kaydedilir.
- **Bu proje:** açık projenin kesim planı önce stoktan yapılır: önce artıklar (parçayı alan en küçüğü), sonra stoktaki
  tam levhalar, en son yeni levha. Malzeme başına hangi kodların kullanılacağı, kaç yeni levha alınacağı, kalacak
  artıklar ve fire (m²) yazılır. **Şu ölçüden büyük kalanları sakla** (varsayılan 300 × 100 mm) neyin artık, neyin
  fire sayılacağını belirler.
- **İş kesildi: stoğu güncelle:** planın kullandığı levha ve artıklar stoktan düşer (işin adıyla), kalan artıklar
  yeni kodlarla stoğa girer; kaynakları kesildikleri levhanın kodudur. **Yeni artıkların etiketleri…** bunların
  barkodlarını hemen basar.
- **Levha planı** sekmesinde **Stoktan kes** işaretliyse plan stoktan çizilir: başlıkta kullanılan levhanın ya da
  artığın kodu, levhada kalacak artıklar yeşil kesikli çizgiyle ve ölçüleriyle görünür.

**Parçaların malzemesi.** Hangi parçanın hangi malzemeden kesileceği. Üstte **paneldeki seçili dolap** ya da **bütün
proje**. Solda parçalar (malzemesinin rengiyle), **Aynı türdekileri seç** bütün kapakları ya da bütün rafları (bütün
projede de) seçer, **Aynı malzemedekileri seç** aynı malzeme ve kalınlıktakileri. Sağda malzemeler: stokta olanlar
önce, her birinin yanında stokta o kalınlıkta kaç levha ve artık olduğu; stokta olmayanlar da listede. Malzemeyi
seçin (ya da yazın), **Seçili parçalara uygula**: her dolap için bir Geri Al adımı; kalınlık aynı kalır. **Dolabın
malzemesi** seçilen parçaları dolabın ayarlarındaki malzemeye döndürür. Altta hangi malzemeden kaç parça ve kaç m²
gerektiği yazar. Çerçeveli kapak tek kapak olarak malzeme alır.

**Bu parça.** Bir parçaya tıklayınca **Levha: malzeme, kenar bandı, desen** grubundaki malzeme listesinde stokta
olanlar önce gelir (renk kutusuyla); altında seçilen malzemeden stokta ne kadar olduğu yazar. Stokta olmayanlar
ayırıcı çizginin altındadır.

**Malzeme yönetimi.** Paneldeki **Malzeme yönetimi** düğmesi (ya da **Freeniture ▸ Tasarım ▸ Malzeme yönetimi…**)
üç sekmeli bir pencere açar: **Proje malzemeleri**, **Levhalarım** ve **Bantlar** (yukarıda "Kenar bantları").

**Proje malzemeleri** sekmesinde projenin kesildiği her levha (bir malzeme bir kalınlıkta) bir satırdır: rengi,
malzeme, kalınlık, kullanıldığı yer (gövde, kapaklar, arkalık, çekmece kutuları, tezgâh, kendi malzemesi olan
parçalar), parça sayısı, m² ve stok durumu ("stoktan N", "alınacak: N levha", "ölçü girilmedi"). Üstte hangi dolapların
listeleneceği (her dolap ya da seçili dolap) ve bir arama kutusu (malzeme, kullanıldığı yer ya da kalınlık) durur.

- **Başkasıyla değiştir…**: seçili levhanın yerine başka bir malzeme ya da kalınlık, gösterilen bütün dolaplarda
  birden gelir; tek **Geri al** adımıdır (bir satıra çift tıklamak da aynısını yapar). Malzeme, renkli malzeme
  seçiciden seçilir (aşağıda).
- **Levhayı düzenle…**: levhanın plaka ölçüsü ve fiyatı (**Levhalarım**); kesim planı ve maliyet bunları kullanır.
  Atölyenin levhaları arasında olmayan bir levhada alışılmış ölçü alınır ve satır "ölçü girilmedi" der.
- **+ Malzeme ekle…**: listenize yeni bir levha (adı, kalınlıkları, plaka ölçüsü ve fiyatı).
- Kendi malzemesi olan parçalar **Dolabın malzemesine dön** ile yeniden dolabın malzemesini alır.

**Malzeme seçici.** **Bu parça**'da ve dolap formunda her malzemenin yanındaki **…** düğmesi renkli, aranabilir bir
liste açar: **Son kullanılanlar**, **Bu projede**, **Stokta**, **Malzemeleriniz** ve **Üretici desenleri**. Adından
ya da renginden bir sözcük yazın (meşe, antrasit, lake…); listede olmayan bir ad da yeni malzeme olarak yazılabilir
(**Enter**). **Bu parça**'da **Uygulanacak yer** sorulur: bu parça, seçili parçalar, bütün kapaklar ve çekmece
önleri, bütün gövde levhaları, arkalık ve çekmece tabanları ya da bütün dolap; tek **Geri al** adımıdır.

**Levhalarım** sekmesi atölyenin levhalarını ölçüsü ve fiyatıyla listeler: malzeme, kalınlık, levha ölçüsü
(ipucunda levhanın m²'si), levha fiyatı, m² fiyatı, desen, rafta. Arama kutusu kelimeyle malzemeyi, sayıyla kalınlığı bulur ("antrasit 18").

![Levhalarım sekmesi](guide/57_my_boards.png)

Sağdaki kartta:

- Malzeme; kalınlık düğmeleri (3, 5, 8, 12, 16, 18, 22, 25, 30, 38 mm; birden çok işaretlenir, her biri ayrı levha
  olur) ve **Başka** kutusu.
- **Standart ölçü düğmeleri**: 2800 × 2100 (Türkiye'de yaygın suntalam, MDF lam), 3660 × 1830 (suntalam uzun levha),
  2800 × 2070 (Avrupa dekor levha), 2440 × 1220 (MDF, kontrplak, HDF; 4 × 8 feet), 2500 × 1250 (kontrplak), 3050 ×
  1220 (kontrplak, HPL), 4100 × 650 (laminat tezgâh) ve daha önce girdiğiniz kendi ölçüler. Boy × en kutuları ve
  **⇄**: boy desen yönüdür; 1830 × 3660 yazsanız da düğme yanar ve "döndürülmüş" notu çıkar.
- Levha başı fiyat ve m² fiyatı; desenli levha için desen kutusu.
- **Rafınızda**: işaretli her kalınlıktan kaç tam levhanın kendi koduyla stoğa gireceği ve yeri.
- **✓ Kaydet** levhaları hemen katalogda saklar: kesim planı bu ölçüye yerleştirir, maliyet tablosu bununla fiyatlar.
  **Kaldır** levhayı listeden çıkarır (programla gelen bir levha program açılınca kendi ölçüsüyle döner).

**Dolap formu.** **8. Malzeme ve kalınlıklar** adımında her malzemenin hemen altında kendi kalınlığı, onun altında
stokta ne kadar olduğu yazar; malzeme listesinde stokta olanlar renk kutusuyla en üsttedir; yanındaki **…** malzeme
seçiciyi açar.

**3B görünüm.** Rengi tanımlı malzemeden parça 3B modelde o renkte görünür; kenar bantları kendi renginde kalır.

Stok, atölyenin veri klasöründe tek bir dosyadır (`stock.json`, bir öncekisi `.bak` olarak saklanır); malzemeler
fiyatlarla aynı dosyadadır (`materials.local.json`).

---

## 7. Ayarlar ve ajan bağlantısı

### Ayarlar ve yönetim merkezi

**⚙ Ayarlar ve yönetim…** düğmesi (**Freeniture · Yardım** araç çubuğunda; ayrıca **Freeniture ▸ Ayarlar**
menüsünün başında) **Freeniture ayarları** penceresini açar. Bütün ayarlar bu tek penceredir. Solda 13 bölüm var:
**Firma ve teklifler**, **Yeni dolap varsayılanları**, **Malzemeler ve kenar bantları**, **Aksesuar ve kataloglar**,
**Bağlantı ve delikler**, **CNC ve makine**, **Çizimler ve etiketler**, **Render**, **Arayüz**, **Dolap formu
adımları**, **Ajan bağlantısı**, **Dosyalar ve yedekler** ve **Gizli menüler**.

- Her ayarın altında ne değiştirdiği, birimi ve varsayılanı yazar ("Varsayılan: 4 mm.").
- Üstteki **Ayarlarda ara** kutusu bütün ayarlarda arar (örneğin "minifiks", "logo", "kâr marjı"); bulunan ayar sarı
  yanar. Formun gizli adımlarını da bulur. **Komut bul…** da ayarları bulup bu pencerede açar.
- Her sayfanın **Varsayılana dön** düğmesi yalnız o sayfanın ayarlarını varsayılana döndürür (önce sorar).
- Bölümlerde ne var:
  - **Firma ve teklifler**: firma bilgileri, logo ve teklif koşulları (**Firma bilgileri, logo ve teklif
    koşulları…**), teklif numarası ön eki, teklif geçerlilik süresi, **Teklif geçmişi…**; fiyatlar: **Genel gider**,
    **Maliyet üzerine kâr (markup)**, KDV, **Para birimi**, **Fiyatları kaydet**.
  - **Yeni dolap varsayılanları**: aşağıda; yeni kavislerin bıçak eni, kanal aralığı ve kabuk payı da burada.
  - **Malzemeler ve kenar bantları**: **Malzeme yönetimi…**, **Kenar bantları…**, **Levha stoku…**; ülkelere göre
    malzeme kütüphaneleri; üretici desenlerinin fotoğrafları (yukarıda "Levha stoku ve malzemeler").
  - **Aksesuar ve kataloglar**: **Yeni dolaplar için menteşe** ve **Yeni dolaplar için ray**; **Aksesuar
    kütüphanesini aç…**.
  - **Bağlantı ve delikler**: yeni dolapların birleşimleri; **Delik şablonları…**, **Kendi bağlantı elemanlarım…**,
    **Üretim kuralları…**, **Seçili dolabın birleşimleri…**.
  - **CNC ve makine**: **Makine profili…**, **Bıçak Yöneticisi…**, **CNC dosyaları** (yazılacak biçimler); panel
    ebatlama ve levha planı: **Testere payı**, **Kenar tıraşı**, **Plan hedefi**, levha stoku.
  - **Çizimler ve etiketler**: çizim PDF'i, parça etiketleri ve kesim listesi dosyasının içerdikleri.
  - **Render**: Blender'ın yolu, varsayılan ışık, kamera ve kalite, her malzemenin görünümü, teklifin resmi.
  - **Arayüz**: **Arayüz dili**, **Birimler** (mm ya da inç), **Yazı boyu**, **Sade arayüz**, **Yeni panel**
    (yukarıda "Yeni panel (deneme)") ve **İstisna işaretleri** (kuraldan farklı parçalar 3B'de çerçeveli).
  - **Dolap formu adımları**, **Ajan bağlantısı**, **Dosyalar ve yedekler**, **Gizli menüler**: aşağıda.
- Malzemeler, stok, kenar bantları, üretim kuralları, makine profili, Bıçak Yöneticisi, şablonlar ve teklif geçmişi
  buradan da bildiğiniz pencereleriyle açılır.

### Arayüz dili

**⚙ ▸ Arayüz** sayfasının başında **Arayüz dili** seçimi vardır (English, Türkçe…). Seçince pencere kapanır ve panel
hemen o dilde açılır; menü ve araç çubuğu yazıları FreeCAD yeniden başlatılınca değişir. **Freeniture ▸ Ayarlar ▸
Dil…** de aynı işi görür.

### Gizli menüler: deneysel özellikler

Masif mobilya, tuval ve bağlı parça tamamen deneyseldir: sonraki sürümler için planlanmıştır, henüz üretim için
değildir. Varsayılan olarak gizlidirler:

- Panelde **Mobilya türü** yalnız **Levha mobilya** ve **Mutfak**'tır; levha mobilyada yalnız **Dolap** vardır
  (Dolap / Tuval / Bağlı parça satırı görünmez).
- **Masif ahşap** sekmesi, "Tuvalde düzenle" menü ve araç çubuğu düğmesi ve "Masif masa", "Bağlı parça: nişte raf",
  "Kendi şablonunuz" dersleri de gizlidir.
- Ajan bu özelliklerin komutlarını çalıştıramaz ve nedenini söyler.

**⚙ ▸ Gizli menüler** sayfasında bu uyarı ve **Deneysel özellikleri göster** kutusu vardır. İşaretleyince panel, dersler
ve ajan hemen geri gelir; menüdeki "Tuvalde düzenle" FreeCAD yeniden başlatılınca gelir.

Bu parçaları içeren eski bir proje her iki durumda da açılır ve parçalarını korur; 3B'de seçilen bir bağlı parça
sayfasını açar (o anda türünün düğmesi görünür).

### Yeni dolap varsayılanları

Her yeni dolapta aynı değerleri yeniden girmek zorunda değilsiniz. Gövde ölçüleri, gövde / kapak / arkalık malzemesi
ve kalınlıkları, çekmece kutusu kalınlığı, üst tabla yerleşimi, raf, arkalık, baza, kapak yerleşimi ve kapak boşluğu,
menteşe, kulp, çekmece tabanı, ray boyu ve bağlantı türü bir kez girilir.

- Hangi değer geçerli? Sıra şöyledir: program < firma varsayılanı < şablon < proje < dolabın kendisi < parça
  istisnası. Sağdaki her zaman soldakini geçer.
- Her satırda değerin nereden geldiği ve **↺** (bir üstteki değere dön) vardır.
- **Her yeni dolap (firma varsayılanı)** ya da **Yalnızca bu projenin yeni dolapları**: ikincisinde değer proje
  dosyasına yazılır.
- Varsayılanı değiştirmek var olan dolapları değiştirmez. **Mevcut dolaplara uygula…** önce neyin değişeceğini
  gösterir, onaydan sonra tek **Geri al** adımıyla uygular; parça istisnaları kalır.
- Katalogda olmayan bir kalınlık seçerseniz uyarı çıkar.
- **Varsayılanlarla yeni dolap** formu bu değerlerle doldurur.

### Menü düzeni

**Dolap formu adımları** sayfasında **Form adımlarının sırası**: dolap formunun adımlarını sürükleyerek ya da
**Yukarı** / **Aşağı** ile sıralarsınız. İşaretini kaldırdığınız adım gizlenir; değerleri korunur ve aramayla geçici
olarak açılır. İlk adım gizlenemez. **Varsayılana dön** ve **Önerilen sıralar** (**Bu sırayı kullan**'a basınca
uygulanır) vardır. Düzen FreeCAD yeniden açılınca da korunur. Eski bir sürümde kaydettiğiniz sıraya yeni adımlar
(Baza ve ayak, Aksesuarlar) kendi yerlerinde eklenir; eski sıradaki **Çekmeceler** adımı **Kapak ve çekmeceler**
adımında kalır.

### Fiyat ve yedekleme

- **Firma ve teklifler ▸ Fiyatlar**: **Genel gider**, **Maliyet üzerine kâr (markup)**, KDV ve **Para birimi**.
  Markup ile kâr marjının farkı bir örnekle yazılır. Geçmiş teklifler kendi fiyatlarını korur.
- **Dosyalar ve yedekler**: veri klasörünü ve çıktı klasörünü açma, **Kendi şablonlarım…**; **Ayarları yedekle…**
  bütün tercihleri tek dosyaya yazar. **Ayarları geri yükle…** önce değişecek ayarları listeler; eski dosya
  `preferences.json.bak` olarak saklanır. Eski düz `preferences.json` dosyası da okunur.

### Ajan bağlantısı ve sesli komut

Bilgisayarınızdaki bir yapay zekâ ajanı (örneğin Claude Desktop) açık FreeCAD penceresindeki projenizi sizin
yerinize değiştirebilir: "raf sayısını 7 yap", "bunu 900 mm yap", "kapakları antrasit yap".

1. **⚙ ▸ Ajan bağlantısı** sayfasını açın.
2. **Bir ajan Freeniture'u kullanabilsin**'i işaretleyin. Bağlantı siz açana kadar kapalıdır ve yalnız bu
   bilgisayarda dinler.
3. İzinleri seçin: **Modeli değiştirebilir** (her değişiklik tek Geri al adımı) ve ayrı olarak **Dosya kaydedebilir
   ve dışa aktarabilir**.
4. **MCP ayarlarını kopyala**'ya basın ve kopyalanan metni Claude Desktop'ta **Settings ▸ Developer ▸ Edit Config**
   ile açılan dosyaya yapıştırın.

- Ajan paneldeki seçili dolabı bilir: "bunu", "şunu" derseniz seçili dolabı anlar.
- Sesle kullanmak için Claude uygulamasının mikrofonunu ya da Windows dikteyi (**Win+H**) kullanın.
- Ajanın yapabildikleri arasında: dolap ekleme ve değiştirme; bir ya da birkaç bölmeye kapak koyma (**door_place**,
  menteşe tarafı ve sayısıyla); bağlantı, arkalık, baza ve ayak, kapak, kulp, çekmece seçeneklerini Türkçe adlarıyla
  sorma (**cabinet_options**); bir parçanın ya da dolabın malzemesini söylendiği gibi değiştirme (**part_material**:
  "sağ dikmeyi meşe rengi suntalam yap", "rafları ceviz yap", "gövdeyi zebrano yap"; tek parça kendi istisnası olur,
  kapaklar / gövde / arkalık / tezgâh dolabın ayarına girer, kütüphanede olmayan renk kütüphaneye eklenir);
  malzemeleri listeleme ve kaydetme (**materials_list**, **material_save**: renk, lif, dekor kodu, dekor fotoğrafı);
  render alma (**render_options**, **render_image**: ışık, kamera, kalite, görünümler); akıllı mutfak (**kitchen_plan**:
  duvar, istenenler, başka öneri; önce önizleme; **kitchen_module**: duvar, modül, genişlik, üstüne üst dolap);
  X-Ray'i açıp kapatma (**view_xray**, akıllı X-Ray da; yalnız görünüştür, modeli değiştirmez); montaj kılavuzuna
  sayfa notu (**assembly_note**).
- **Tek bir kapak**: bir kapağın menteşe sayısı, menteşe kenarı ya da açısı **part_change** ile yalnız o kapağa
  verilir ("sağ üstteki kapağa 4 menteşe koy"); öbür kapaklar değişmez. Kapaktan uzun bir çubuk kulp, delik aralığı
  nedeniyle reddedilir; kulp artık sessizce kaybolmaz.
- Dolabın yeni ayarları da ajanın elindedir: üst ve alt tabla (`bottom_mount`: inside ya da under,
  `bottom_front_overhang`, `bottom_left_overhang`, `bottom_right_overhang`); raf aralığı (`shelf_layouts`, ör.
  `["300 = = 400"]`; `[]` eşit aralığa döner); çekmeceler (`drawer_heights`, alttan üste, 0 = ortak pay);
  menteşenin kapak ucuna mesafesi (`hinge_end`); kavisli kenarlar (`bends`, ör. `["front_left radius=150
  extend=40"]`, `kerf_width`, `kerf_pitch`, `kerf_skin`); parçanın kendi işlemleri ve deliği (`part_change` ile `ops`
  metninde `chamfer`, `roundover`, `cove`; `holes`; çekmece klapasına `depth` ve `box`; `shape`); teknik resim
  paftaları (`drawing_sheets`, `export_sheets_pdf`); kesim listesi sütunları (`export_cutlist_csv` için `profile:
  "custom"` ve `columns`); baza ve ayak (`base_type`: plinth, legs, plinth_legs; `leg_model`,
  `leg_colour`, `leg_accent`, `leg_top`, `leg_bottom`, `leg_inset`, `plinth_back`, `plinth_back_setback`,
  `plinth_supports`, `plinth_support_positions`); kulplar (`handle_model`, `handle_finish`, `drawer_handles`: same ya
  da own, `drawer_handle_model`, `drawer_handle_spacing`, `drawer_handle_position`, `drawer_handle_finish`); raflar
  (`shelf_support`: pins, rafix, hidden, fixed; `shelf_pin_line`: shelves ya da full, `pin_line_bottom`,
  `pin_line_top`); tek bir levhanın kalınlığı (`part_change` ile `thickness`).

## 8. Sık karşılaşılan sorunlar

### Düğme gri, basılmıyor

- **＋ Dolabı ekle** griyse formdaki değerlerle dolap yapılamıyordur. Düğmenin üstündeki kırmızı yazı nedenini söyler.
  Değeri düzeltin; düğme yeniden mavi olur.

  ![Gri düğme ve nedeni](guide/20_grey_button.png)

- **✓ Değişiklikleri uygula** griyse listede seçili dolap yoktur. Listeden bir dolap seçin. Beyaz ve kesik çizgiliyse
  gri değildir: form dolapla aynıdır, uygulanacak bir değişiklik yoktur (yine de basabilirsiniz).
- Araç çubuğundaki **Kaydet** griyse projede henüz bir şey yoktur.
- **3B**, **Ön**, **Üst**, **Yan** griyse açık proje yoktur. **Yeni proje**'ye ya da **Aç**'a basın.
- **Mobilya türü** **Mutfak** iken dolap düğmeleri bekler. Dolap için **Levha mobilya ▸ Dolap**'ı seçin.

### "Önce bir proje açın veya oluşturun."

Henüz açık proje yoktur. **Yeni proje**'ye ya da **Aç**'a basın, sonra yeniden deneyin.

### "Proje FreeCAD'de kapatılmış; yeniden açın."

Projenin penceresini FreeCAD'de kapattınız. **Aç**'a basıp projeyi yeniden açın.

### "Önce odayı oluşturun (2. adım)."

Pencere ve kapı bir duvara konur. Önce **2. Oda ve duvarlar** adımında **Odayı oluştur**'a basın
ya da bir hazır mutfak seçin.

### Panel ekrana sığmıyor

- Adımlar tek tek açılır. Kullanmadığınız adımlar kapalı kalır.
- Panelin içinde fareyle aşağı kaydırın. Fare tekerleği değerleri değiştirmez; yalnız sayfayı kaydırır.
- Panelin sağ kenarından tutup genişletin. Panel 370 piksele kadar daraltılabilir; dar panelde resimli düğmeler ve
  düğme satırları bir alt satıra akar.
- Panelin başlığına çift tıklayın. Panel ayrı bir pencere olur; büyütebilirsiniz.
- FreeCAD'in öbür panelleri açıksa **Sade arayüz**'e basın.
- **Çizimler ve listeler**'deki alt yazı kutusunu ayıraçtan tutup aşağı çekin.

### "… zaten var. Yerine yenisi yazılsın mı?"

Aynı adla bir dosya zaten var. **Evet** derseniz yeni dosya yazılır, eskisi `.bak` ile biten bir adla saklanır.
**Hayır** derseniz hiçbir şey değişmez.

![Dosya zaten var](guide/26_replace_file.png)

### Menü yazıları hâlâ İngilizce

Dili **⚙ ▸ Arayüz ▸ Arayüz dili** ile (ya da **Freeniture ▸ Ayarlar ▸ Dil…** ile) değiştirdiyseniz
panel hemen değişir. Menü ve araç çubuğu yazıları FreeCAD'i yeniden başlatınca değişir.

### "… dolabının dışında parça kopyaları kalmış"

FreeCAD'de Geri al'dan sonra bir dolabın delikli kesimleri, levhaları ya da kulpları dolap grubunun dışında
kalabilir: rapor görünümünde "Link(s) … go out of the allowed scope" uyarıları çıkar, kapaklar üst üste binmiş
görünür. Panel bunu "… dolabının dışında parça kopyaları kalmış" diye söyler. Dolabı seçip **✓ Değişiklikleri
uygula**'ya basın: kopyalar silinir. Dolabın her yeniden kurulması da önce bunları temizler.

### "Mevcut ayarlar menteşe-raf çakışmasına neden oluyor"

Bir menteşe rafa ya da sabit tablaya denk geliyor ve raftan kaçırılamıyor. Uyarının yanındaki **Hızlı ayar…**'a basın
ve önerilen menteşe mesafesi ya da raf sayılarından birini seçin, sonra **✓ Değişiklikleri uygula**'ya basın (yukarıda
"Raf aralığı").

### FreeCAD açıkken FreeCAD testleri

Bu yalnız eklentiyi geliştirenler içindir. `tools/run_freecad_tests.py` FreeCAD açıkken çalışmaz ve
"FreeCAD is open" der. Önce FreeCAD'i kapatın. Sizin FreeCAD ayarlarınıza ve dosyalarınıza dokunulmaz.

### Başka bir sorun

"İşlem tamamlanamadı" yazarsa ayrıntılar Freeniture günlük dosyasındadır. Projeyi kaydedin, FreeCAD'i yeniden
başlatın ve tekrar deneyin. Sorun sürerse günlük dosyasıyla birlikte bize yazın.

---

## 9. Kısayollar ve ipuçları

| Ne yapmak istiyorsunuz? | Nasıl? |
|---|---|
| Son değişikliği geri almak | **Ctrl+Z** (FreeCAD'in **Geri al**'ı) |
| Geri alınanı yeniden yapmak | **Ctrl+Y** |
| Yazdığınız sayıyı onaylamak | **Enter** |
| Bir sonraki alana geçmek | **Tab** |
| Değeri hızlı büyütmek | **+** düğmesini basılı tutun |
| Panel ya da çizimler kaybolursa | Araç çubuğunda **Freeniture paneli** ya da **Çizimler ve listeler** |
| Bu kılavuzu açmak | Araç çubuğunda ya da **Freeniture ▸ Yardım** menüsünde **Kılavuz** |
| Tek bir parçayı değiştirmek | 3B'de parçaya tıklayın (ya da **Parça seç**) |
| Birkaç parçayı birden değiştirmek | **Ctrl** basılıyken tıklayın |
| **Ekle** ya da **Uygula**'ya basmak | **Ctrl+Enter** (imleç paneldeyken) |
| Formun 1–9. adımını açmak | **Alt+1** … **Alt+9** |
| Bir alanın resimli ipucu | **Ctrl+F1** |
| Mobilyanın içini görmek | **X-Ray** (**X, R**) ya da **Akıllı X-Ray** (**X, A**) |
| Kapakları ve çekmeceleri açmak | **Aç / kapat** (**X, O**) |
| Arkadaki parçayı seçmek | **Shift+tık** ya da **Arkadan Seç** (**X, S**) |
| Dolabın dış ölçülerini görmek | **Dolap ölçüsü** (**M, S**) |
| İki nokta arasını ölçmek | **Şerit metre** (**M, T**); bitirmek için **Esc** ya da sağ tık |
| Yazıları büyütmek | **Freeniture ▸ Ayarlar** menüsünde **Yazı boyu…** (%100, %115 ya da %130) |
| Adım adım öğrenmek | Araç çubuğunda **Dersler** ya da **Freeniture ▸ Yardım ▸ Dersler…** |
| Bir komutu, çıktıyı ya da ayarı bulmak | **Komut bul…** (**Ctrl+Shift+P**) |
| Ayarları bulmak | Araç çubuğundaki **⚙**, sonra **Ayarlarda ara** kutusu |
| Paftadaki son değişikliği geri almak | Teknik resim sekmesindeyken **Ctrl+Z**; yinelemek için **Ctrl+Y** |

- **+** ve **−** ölçüleri 10 mm'lik adımlarla değiştirir. Tam ölçü için kutuya yazın.
- Sarı kutu her alanı açıklar. Emin değilseniz önce oraya bakın.
- Panel ile model ayrıdır: form değişince model hemen değişmez. **＋ Dolabı ekle** ya da
  **✓ Değişiklikleri uygula** modeli değiştirir.
- 3B'de bir levhaya tıklayınca o dolap seçilir ve **Bu parça** açılır. İçini görmek için **Kapaklar** kutusunu
  kaldırın. Sağdaki **Freeniture: dolaplar ve parçalar** penceresinin ağacında da parçaya tıklayabilirsiniz.
- Fiyatlarınız ve cihaz ölçüleriniz yalnız bu bilgisayarda saklanır. Güncellemeler onları silmez.
- Ölçüler 32 mm sistemine ve Avrupa aksesuarlarına göredir. Tedarikçinizin kataloğuyla karşılaştırın.

Kolay gelsin, ustam!

---

*Bu kılavuzdaki panel resimleri `tools/guide_screens.py` ile programın kendisinden çıkarılır; böylece hep
güncel kalır. 3B resimler FreeCAD'den alınmıştır.*
