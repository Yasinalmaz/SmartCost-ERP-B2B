import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import '../ortak.dart';
import '../sepet.dart';
import '../tema.dart';

/// Müşterinin istediği ölçüde ürün tasarladığı ekran.
/// Komutla: "175x210, 25 cm yüksekliğinde golden yatak" -> yapay zekâ ölçüleri anlar, ölçüp biçer, fiyatlar.
/// Formla: ürün tipi, ölçüler ve malzemeler seçilir.
class OzelOlcuSayfasi extends StatefulWidget {
  const OzelOlcuSayfasi({super.key, required this.sepeteGit});
  final VoidCallback sepeteGit;

  @override
  State<OzelOlcuSayfasi> createState() => _OzelOlcuSayfasiState();
}

class _OzelOlcuSayfasiState extends State<OzelOlcuSayfasi> {
  int _mod = 0; // 0: komut, 1: form
  final _komut = TextEditingController();
  bool _bekliyor = false;
  List<Map<String, dynamic>> _sonuclar = [];
  List<String> _anlasilmayan = [];
  int _eklenen = 0;

  // form
  Map<String, dynamic>? _secenekler;
  String? _secenekHatasi;
  String? _tip;
  String? _model;
  String _sekil = 'dikdortgen';
  String? _kumas;
  String? _sunger;
  String? _dolgu;
  final _en = TextEditingController();
  final _boy = TextEditingController();
  final _yukseklik = TextEditingController();

  static const _ornekler = [
    'Otelimiz için 175x210 cm, 25 cm yüksekliğinde golden yatak 4 adet',
    'Sedir minderi 200x70x12 cm, sert sünger, kadife kumaş, 3 tane',
    '220x240 kaz tüyü yorgan ve 2 adet 50x90 kaz tüyü yastık',
    'Çapı 45 cm, 5 cm kalınlığında yuvarlak keten minder, 6 adet',
    '1,70 x 2,20 m lastikli çarşaf 30 cm yüksekliğinde 10 adet',
  ];

  @override
  void initState() {
    super.initState();
    _seceneklerYukle();
  }

  @override
  void dispose() {
    for (final c in [_komut, _en, _boy, _yukseklik]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _seceneklerYukle() async {
    try {
      final s = await Api.get('/ozel-olcu/secenekler') as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _secenekler = s;
        _secenekHatasi = null;
      });
      _tipSec('yatak');
    } on ApiHata catch (e) {
      if (mounted) setState(() => _secenekHatasi = e.mesaj);
    }
  }

  List<Map<String, dynamic>> get _tipler =>
      ((_secenekler?['tipler'] as List<dynamic>?) ?? []).cast<Map<String, dynamic>>();

  Map<String, dynamic>? get _secilenTip {
    for (final t in _tipler) {
      if (t['tip'] == _tip) return t;
    }
    return null;
  }

  void _tipSec(String tip) {
    setState(() {
      _tip = tip;
      _model = null;
      _sekil = 'dikdortgen';
      final t = _secilenTip;
      final m = (t?['malzemeler'] as Map<String, dynamic>?) ?? {};
      _kumas = m['kumas'] as String?;
      _sunger = m['sunger'] as String?;
      _dolgu = m['dolgu'] as String?;
      final std = t?['std_yukseklik'];
      _yukseklik.text = std == null ? '' : '$std';
    });
  }

  Future<void> _komutlaFiyatla() async {
    if (_komut.text.trim().isEmpty) {
      bildir(context, 'Lütfen ne istediğinizi yazın.', hata: true);
      return;
    }
    setState(() => _bekliyor = true);
    try {
      final c = await Api.post('/ozel-olcu/analiz', {'talep': _komut.text}) as Map<String, dynamic>;
      setState(() {
        _sonuclar = (c['kalemler'] as List<dynamic>).cast<Map<String, dynamic>>();
        _anlasilmayan = (c['anlasilmayan'] as List<dynamic>).cast<String>();
      });
      if (_sonuclar.isEmpty && mounted) {
        bildir(context, 'Ürün tipi tanınamadı. Örn: yatak, minder, yorgan, çarşaf, pike, nevresim.', hata: true);
      }
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  double? _sayi(TextEditingController c) => double.tryParse(c.text.replaceAll(',', '.'));

  Future<void> _formlaFiyatla() async {
    final t = _secilenTip;
    if (t == null) return;
    final spec = <String, Object?>{
      'tip': _tip,
      'en_cm': _sayi(_en),
      'boy_cm': (_sekil == 'yuvarlak' || t['boy'] == null) ? null : _sayi(_boy),
      'yukseklik_cm': t['yukseklik'] == null ? null : _sayi(_yukseklik),
      'sekil': _sekil,
      'kumas': _kumas,
      'sunger': _sunger,
      'dolgu': _dolgu,
      'model': _model,
      'adet': 1,
    };
    setState(() => _bekliyor = true);
    try {
      final r = await Api.post('/ozel-olcu/fiyatla', spec) as Map<String, dynamic>;
      setState(() {
        _sonuclar = [r];
        _anlasilmayan = [];
      });
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  void _sepeteEkle(Map<String, dynamic> sonuc, int adet) {
    sepet.ozelEkle(sonuc, adet);
    setState(() => _eklenen++);
    bildir(context, '${sonuc['urun_adi']} × $adet sepete eklendi');
  }

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(16, 28, 16, 40),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1120),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const _Baslik(),
            const SizedBox(height: 20),
            Align(
              alignment: Alignment.centerLeft,
              child: SegmentedButton<int>(
                segments: const [
                  ButtonSegment(value: 0, icon: Icon(Icons.auto_awesome), label: Text('Komutla anlat')),
                  ButtonSegment(value: 1, icon: Icon(Icons.tune), label: Text('Formla tasarla')),
                ],
                selected: {_mod},
                onSelectionChanged: (s) => setState(() => _mod = s.first),
              ),
            ),
            const SizedBox(height: 14),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: _mod == 0 ? _komutAlani() : _formAlani(),
              ),
            ),
            if (_anlasilmayan.isNotEmpty) ...[
              const SizedBox(height: 12),
              Text('Anlaşılamayan ifadeler: ${_anlasilmayan.join(' · ')}', style: const TextStyle(color: sari)),
            ],
            for (final s in _sonuclar) ...[
              const SizedBox(height: 18),
              OzelSonucKarti(key: ObjectKey(s), sonuc: s, sepeteEkle: (adet) => _sepeteEkle(s, adet)),
            ],
            if (_eklenen > 0) ...[
              const SizedBox(height: 18),
              Align(
                alignment: Alignment.centerRight,
                child: FilledButton.icon(
                  onPressed: widget.sepeteGit,
                  icon: const Icon(Icons.shopping_cart_checkout),
                  label: const Text('Sepete Git ve Teklif Al'),
                ),
              ),
            ],
          ]),
        ),
      ),
    );
  }

  Widget _komutAlani() {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      TextField(
        controller: _komut,
        minLines: 3,
        maxLines: 8,
        decoration: const InputDecoration(
          fillColor: zemin,
          hintText: 'Örn: 175x210 cm, 25 cm yüksekliğinde visco yatak 2 adet ve 60x60x10 kadife minder 8 adet',
        ),
      ),
      const SizedBox(height: 12),
      const Text('Örnek komutlar', style: TextStyle(color: gri, fontSize: 12, fontWeight: FontWeight.w600)),
      const SizedBox(height: 8),
      Wrap(spacing: 8, runSpacing: 8, children: [
        for (final o in _ornekler)
          ActionChip(
            avatar: const Icon(Icons.bolt, size: 16, color: vurgu),
            label: Text(o.length > 42 ? '${o.substring(0, 40)}…' : o),
            tooltip: o,
            onPressed: () => setState(() => _komut.text = o),
          ),
      ]),
      const SizedBox(height: 16),
      Align(alignment: Alignment.centerRight, child: _fiyatlaDugmesi(_komutlaFiyatla)),
    ]);
  }

  Widget _fiyatlaDugmesi(VoidCallback islem) {
    return FilledButton.icon(
      style: FilledButton.styleFrom(backgroundColor: vurgu, padding: const EdgeInsets.symmetric(horizontal: 24)),
      onPressed: _bekliyor ? null : islem,
      icon: _bekliyor
          ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
          : const Icon(Icons.straighten),
      label: const Text('Ölç, Biç ve Fiyatla'),
    );
  }

  Widget _secim<T>(String etiket, T? deger, List<DropdownMenuItem<T>> ogeler, ValueChanged<T?> degisti,
      {double genislik = 240}) {
    return SizedBox(
      width: genislik,
      child: InputDecorator(
        decoration: InputDecoration(labelText: etiket),
        child: DropdownButtonHideUnderline(
          child: DropdownButton<T>(isDense: true, isExpanded: true, value: deger, items: ogeler, onChanged: degisti),
        ),
      ),
    );
  }

  Widget _sayiAlani(String etiket, TextEditingController c, List<dynamic>? sinir) {
    return SizedBox(
      width: 150,
      child: TextField(
        controller: c,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
        decoration: InputDecoration(
          labelText: etiket,
          suffixText: 'cm',
          helperText: sinir == null ? null : '${sinir[0]}–${sinir[1]} cm',
        ),
      ),
    );
  }

  List<DropdownMenuItem<String>> _malzemeOgeleri(String anahtar) => [
        for (final m in ((_secenekler?[anahtar] as List<dynamic>?) ?? []).cast<Map<String, dynamic>>())
          DropdownMenuItem(value: m['kod'] as String, child: Text(m['ad'] as String)),
      ];

  Widget _formAlani() {
    if (_secenekHatasi != null) return HataGorunumu(hata: _secenekHatasi, tekrarDene: _seceneklerYukle);
    if (_secenekler == null) return const Yukleniyor();
    final t = _secilenTip;
    if (t == null) return const Yukleniyor();
    final malzemeler = (t['malzemeler'] as Map<String, dynamic>?) ?? {};
    final modeller = ((t['modeller'] as List<dynamic>?) ?? []).cast<String>();
    final yuvarlak = _sekil == 'yuvarlak';

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(spacing: 14, runSpacing: 16, crossAxisAlignment: WrapCrossAlignment.center, children: [
        _secim<String>('Ürün tipi', _tip, [
          for (final x in _tipler) DropdownMenuItem(value: x['tip'] as String, child: Text(x['ad'] as String)),
        ], (v) {
          if (v != null) _tipSec(v);
        }),
        if (modeller.isNotEmpty)
          _secim<String?>('Model / seri', _model, [
            const DropdownMenuItem<String?>(value: null, child: Text('Otomatik (orta segment)')),
            for (final m in modeller) DropdownMenuItem<String?>(value: m, child: Text(m, overflow: TextOverflow.ellipsis)),
          ], (v) => setState(() => _model = v), genislik: 300),
        if (_tip == 'minder')
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'dikdortgen', label: Text('Dikdörtgen')),
              ButtonSegment(value: 'yuvarlak', label: Text('Yuvarlak')),
            ],
            selected: {_sekil},
            onSelectionChanged: (s) => setState(() => _sekil = s.first),
          ),
      ]),
      const SizedBox(height: 18),
      Wrap(spacing: 14, runSpacing: 16, children: [
        _sayiAlani(yuvarlak ? 'Çap' : (_tip == 'baslik' ? 'Genişlik' : 'En'), _en, t['en'] as List<dynamic>?),
        if (!yuvarlak && t['boy'] != null) _sayiAlani('Boy', _boy, t['boy'] as List<dynamic>?),
        if (t['yukseklik'] != null)
          _sayiAlani(_tip == 'minder' ? 'Kalınlık' : 'Yükseklik', _yukseklik, t['yukseklik'] as List<dynamic>?),
      ]),
      const SizedBox(height: 18),
      Wrap(spacing: 14, runSpacing: 16, children: [
        if (malzemeler.containsKey('kumas'))
          _secim<String>('Kumaş', _kumas, _malzemeOgeleri('kumaslar'), (v) => setState(() => _kumas = v)),
        if (malzemeler.containsKey('sunger'))
          _secim<String>('Sünger', _sunger, _malzemeOgeleri('sungerler'), (v) => setState(() => _sunger = v)),
        if (malzemeler.containsKey('dolgu'))
          _secim<String>('Dolgu', _dolgu, _malzemeOgeleri('dolgular'), (v) => setState(() => _dolgu = v)),
      ]),
      const SizedBox(height: 10),
      Text(
        t['yontem'] == 'katalog_olcek'
            ? 'Bu ürün, katalogdaki aynı serinin ebatlarından öğrenilen ölçek modeliyle fiyatlanır.'
            : 'Bu ürün, kumaş/sünger/dolgu ve işçilik maliyetlerinden (malzeme listesi) fiyatlanır.',
        style: const TextStyle(color: gri, fontSize: 12.5),
      ),
      const SizedBox(height: 16),
      Align(alignment: Alignment.centerRight, child: _fiyatlaDugmesi(_formlaFiyatla)),
    ]);
  }
}

class _Baslik extends StatelessWidget {
  const _Baslik();

  @override
  Widget build(BuildContext context) {
    Widget adim(String no, String metin, IconData ikon) => Padding(
          padding: const EdgeInsets.only(right: 18, top: 8),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            CircleAvatar(radius: 12, backgroundColor: vurgu, child: Text(no, style: const TextStyle(color: Colors.white, fontSize: 12))),
            const SizedBox(width: 8),
            Icon(ikon, color: Colors.white70, size: 18),
            const SizedBox(width: 6),
            Text(metin, style: const TextStyle(color: Colors.white)),
          ]),
        );
    return Container(
      padding: const EdgeInsets.all(26),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(18),
        gradient: const LinearGradient(colors: [lacivert, lacivertAcik]),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('Özel Ölçü Tasarla', style: TextStyle(color: Colors.white, fontSize: 26, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        Text(
          'Yatak, minder, yorgan veya tekstil ürününü istediğiniz ölçüde tarif edin. '
          'Yapay zekâ ölçüleri anlar, kumaşı ve süngeri ölçüp biçer, size özel fiyat çıkarır.',
          style: TextStyle(color: Colors.white.withValues(alpha: 0.8), height: 1.45),
        ),
        const SizedBox(height: 8),
        Wrap(children: [
          adim('1', 'Anlat', Icons.chat_outlined),
          adim('2', 'Ölç ve biç', Icons.content_cut),
          adim('3', 'Özel fiyat', Icons.request_quote_outlined),
        ]),
      ]),
    );
  }
}

// ======================================================================= sonuç kartı
class OzelSonucKarti extends StatefulWidget {
  const OzelSonucKarti({super.key, required this.sonuc, required this.sepeteEkle});
  final Map<String, dynamic> sonuc;
  final ValueChanged<int> sepeteEkle;

  @override
  State<OzelSonucKarti> createState() => _OzelSonucKartiState();
}

class _OzelSonucKartiState extends State<OzelSonucKarti> {
  late int _adet;

  Map<String, dynamic> get s => widget.sonuc;

  @override
  void initState() {
    super.initState();
    final spec = s['spec'] as Map<String, dynamic>?;
    _adet = ((spec?['adet'] as num?) ?? 1).toInt();
  }

  @override
  Widget build(BuildContext context) {
    if (s['gecerli'] != true) {
      final spec = s['spec'] as Map<String, dynamic>? ?? {};
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Icon(Icons.error_outline, color: kirmizi),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('“${spec['kaynak_metin'] ?? spec['tip'] ?? ''}” fiyatlanamadı',
                    style: const TextStyle(fontWeight: FontWeight.w700, color: kirmizi)),
                for (final h in (s['hatalar'] as List<dynamic>)) Text('• $h'),
              ]),
            ),
          ]),
        ),
      );
    }
    final genis = MediaQuery.sizeOf(context).width >= 900;
    final sol = _olcupBicme();
    final sag = _fiyatPaneli();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _ust(),
          const Padding(padding: EdgeInsets.symmetric(vertical: 14), child: Divider()),
          if (genis)
            Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Expanded(flex: 3, child: sol),
              const SizedBox(width: 22),
              Expanded(flex: 2, child: sag),
            ])
          else ...[
            sol,
            const SizedBox(height: 18),
            sag,
          ],
        ]),
      ),
    );
  }

  Widget _ust() {
    final katalog = s['yontem'] == 'katalog_olcek';
    final spec = s['spec'] as Map<String, dynamic>;
    return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const KategoriGorseli(kategori: 'OZEL URETIM', boyut: 56, yuvarlak: 12),
      const SizedBox(width: 14),
      Expanded(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(s['urun_adi'] as String, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: lacivert)),
          const SizedBox(height: 4),
          if (spec['kaynak_metin'] != null)
            Text('Komuttan anlaşılan: “${spec['kaynak_metin']}”',
                style: const TextStyle(color: gri, fontSize: 12.5, fontStyle: FontStyle.italic)),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 6, children: [
            Rozet(katalog ? 'Yapay zekâ ölçek modeli' : 'Malzeme listesi (BOM)',
                renk: katalog ? const Color(0xFF2563EB) : vurgu, ikon: katalog ? Icons.auto_awesome : Icons.receipt_long),
            if (s['standart_urun'] == true) const Rozet('Katalogda birebir var – stoklu ürün', renk: yesil, ikon: Icons.check),
          ]),
        ]),
      ),
    ]);
  }

  Widget _olcupBicme() {
    final olcum = (s['olcum'] as Map<String, dynamic>?) ?? {};
    final plan = s['kesim_plani'] as Map<String, dynamic>?;
    final liste = ((s['malzeme_listesi'] as List<dynamic>?) ?? []).cast<Map<String, dynamic>>();
    final fiyatli = s['yontem'] == 'malzeme_listesi';
    Widget bilgi(String etiket, String deger) => Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(color: zemin, borderRadius: BorderRadius.circular(10)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(etiket, style: const TextStyle(color: gri, fontSize: 11.5)),
            Text(deger, style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert)),
          ]),
        );
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('Ölçüp biçme', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15, color: lacivert)),
      const SizedBox(height: 10),
      Wrap(spacing: 8, runSpacing: 8, children: [
        if (olcum['alan_m2'] != null) bilgi('Alan', '${ondalik(olcum['alan_m2'] as num, 3)} m²'),
        if (olcum['hacim_m3'] != null) bilgi('Hacim', '${ondalik(olcum['hacim_m3'] as num, 3)} m³'),
        if (olcum['cevre_m'] != null) bilgi('Çevre', '${ondalik(olcum['cevre_m'] as num)} m'),
        if (olcum['genislik_cm'] != null) bilgi('Genişlik', '${ondalik(olcum['genislik_cm'] as num)} cm'),
        if (plan != null) ...[
          bilgi('Kumaş', '${ondalik(plan['uzunluk_m'] as num)} m × ${plan['rulo_eni_cm']} cm'),
          bilgi('Fire', '%${ondalik(plan['fire_yuzde'] as num, 1)}'),
        ],
      ]),
      if (plan != null) ...[
        const SizedBox(height: 14),
        KesimPlaniCizimi(plan: plan),
      ],
      if (liste.isNotEmpty) ...[
        const SizedBox(height: 16),
        Text(fiyatli ? 'Malzeme ve işçilik listesi (fiyatın dayanağı)' : 'Üretim için malzeme ve işçilik ihtiyacı',
            style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert)),
        const SizedBox(height: 8),
        MaliyetDokumu(liste: liste, ozet: s['maliyet_ozeti'] as Map<String, dynamic>?),
        if (!fiyatli && s['maliyet_ozeti'] != null)
          const Padding(
            padding: EdgeInsets.only(top: 8),
            child: Text(
              'Listedeki kalemlerin doğrudan üretim maliyetidir. Satış fiyatı katalog ölçek modelinden gelir; '
              'aradaki fark genel gider, ambalaj, sevkiyat, marka ve kâr payını karşılar.',
              style: TextStyle(color: gri, fontSize: 12, height: 1.4),
            ),
          ),
      ],
    ]);
  }

  Widget _fiyatPaneli() {
    final f = s['fiyat'] as Map<String, dynamic>;
    final birim = f['birim_fiyat'] as num;
    final referanslar = ((s['referanslar'] as List<dynamic>?) ?? []).cast<Map<String, dynamic>>();
    final uyarilar = ((s['uyarilar'] as List<dynamic>?) ?? []).cast<String>();
    final carpani = (f['yukseklik_carpani'] as num?) ?? 1;
    final fark = (f['ozel_uretim_farki'] as num?) ?? 0;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: zemin, borderRadius: BorderRadius.circular(14)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Text('Fiyat hesabı', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15, color: lacivert)),
        const SizedBox(height: 8),
        TutarSatiri('Baz fiyat', f['baz_fiyat'] as num),
        Text(f['baz_aciklama'] as String, style: const TextStyle(color: gri, fontSize: 12)),
        if (carpani != 1)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text('Yükseklik çarpanı: ×${ondalik(carpani, 3)}', style: const TextStyle(fontSize: 13)),
          ),
        if (fark > 0) TutarSatiri('Özel üretim farkı', fark),
        const Divider(),
        TutarSatiri('Birim fiyat', birim, vurgulu: true),
        const Text('Teklifte %15 operasyon ve %20 kâr eklenir.', style: TextStyle(color: gri, fontSize: 12)),
        if (f['beklenen_hata_yuzde'] != null) ...[
          const SizedBox(height: 8),
          Rozet('Model ortalama hatası %${ondalik(f['beklenen_hata_yuzde'] as num, 1)}',
              renk: const Color(0xFF2563EB), ikon: Icons.insights),
        ],
        if (referanslar.isNotEmpty) ...[
          const SizedBox(height: 10),
          const Text('Katalogdaki yakın ölçüler', style: TextStyle(color: gri, fontSize: 12, fontWeight: FontWeight.w600)),
          for (final r in referanslar)
            Row(children: [
              Expanded(child: Text(r['urun_adi'] as String, style: const TextStyle(fontSize: 12.5), overflow: TextOverflow.ellipsis)),
              Text(tl(r['fiyat'] as num), style: const TextStyle(fontSize: 12.5)),
            ]),
        ],
        for (final u in uyarilar)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Icon(Icons.info_outline, color: sari, size: 18),
              const SizedBox(width: 6),
              Expanded(child: Text(u, style: const TextStyle(color: sari, fontSize: 12.5))),
            ]),
          ),
        const SizedBox(height: 14),
        Row(children: [
          AdetSecici(adet: _adet, max: 500, degisti: (a) => setState(() => _adet = a)),
          const SizedBox(width: 10),
          Expanded(
            child: FilledButton.icon(
              onPressed: () => widget.sepeteEkle(_adet),
              icon: const Icon(Icons.add_shopping_cart),
              label: FittedBox(child: Text('Sepete Ekle · ${tl(birim * _adet)}')),
            ),
          ),
        ]),
      ]),
    );
  }
}

// ======================================================================= kesim planı çizimi
class KesimPlaniCizimi extends StatelessWidget {
  const KesimPlaniCizimi({super.key, required this.plan});
  final Map<String, dynamic> plan;

  static const renkler = [
    Color(0xFF2A78D6), Color(0xFF1BAF7A), Color(0xFFEB6834), Color(0xFF6250D6), Color(0xFFEDA100), Color(0xFFE87BA4),
  ];

  @override
  Widget build(BuildContext context) {
    final rulo = (plan['rulo_eni_cm'] as num).toDouble();
    final uzunluk = (plan['uzunluk_m'] as num).toDouble() * 100;
    final parcalar = (plan['yerlesim'] as List<dynamic>).cast<Map<String, dynamic>>();
    final adlar = <String>[];
    for (final p in parcalar) {
      final ad = (p['ad'] as String).split(' (').first;
      if (!adlar.contains(ad)) adlar.add(ad);
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(
        'Kesim planı · ${rulo.toStringAsFixed(0)} cm rulo · ${ondalik(uzunluk / 100)} m · ${plan['parca_sayisi']} parça'
        '${(plan['ek_dikis'] as num) > 0 ? ' · ${plan['ek_dikis']} ek dikiş' : ''}',
        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
      ),
      const SizedBox(height: 8),
      LayoutBuilder(builder: (context, c) {
        final olcek = [c.maxWidth / uzunluk, 150 / rulo].reduce((a, b) => a < b ? a : b);
        return SizedBox(
          width: uzunluk * olcek,
          height: rulo * olcek,
          child: CustomPaint(painter: _KesimBoyaci(parcalar, adlar, olcek, rulo, uzunluk)),
        );
      }),
      const SizedBox(height: 6),
      Wrap(spacing: 12, runSpacing: 4, children: [
        for (var i = 0; i < adlar.length; i++)
          Row(mainAxisSize: MainAxisSize.min, children: [
            Container(width: 10, height: 10, decoration: BoxDecoration(color: renkler[i % renkler.length], borderRadius: BorderRadius.circular(2))),
            const SizedBox(width: 4),
            Text(adlar[i], style: const TextStyle(fontSize: 11.5, color: gri)),
          ]),
        const Text('· gri alan: fire', style: TextStyle(fontSize: 11.5, color: gri)),
      ]),
    ]);
  }
}

class _KesimBoyaci extends CustomPainter {
  _KesimBoyaci(this.parcalar, this.adlar, this.olcek, this.rulo, this.uzunluk);
  final List<Map<String, dynamic>> parcalar;
  final List<String> adlar;
  final double olcek;
  final double rulo;
  final double uzunluk;

  @override
  void paint(Canvas canvas, Size size) {
    final tum = Rect.fromLTWH(0, 0, uzunluk * olcek, rulo * olcek);
    canvas.drawRect(tum, Paint()..color = const Color(0xFFE9E8E3));
    for (final p in parcalar) {
      final ad = (p['ad'] as String).split(' (').first;
      final renk = KesimPlaniCizimi.renkler[adlar.indexOf(ad) % KesimPlaniCizimi.renkler.length];
      // plan: x rulo eni boyunca, y rulo uzunluğu boyunca -> çizimde uzunluk yatay eksende
      final r = Rect.fromLTWH(
        (p['y'] as num).toDouble() * olcek,
        (p['x'] as num).toDouble() * olcek,
        (p['boy'] as num).toDouble() * olcek,
        (p['en'] as num).toDouble() * olcek,
      );
      canvas.drawRect(r, Paint()..color = renk.withValues(alpha: 0.8));
      canvas.drawRect(r, Paint()
        ..color = Colors.white
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5);
      if (r.width > 50 && r.height > 18) {
        final tp = TextPainter(
          text: TextSpan(text: ad, style: const TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w600)),
          textDirection: TextDirection.ltr,
          maxLines: 2,
          ellipsis: '…',
        )..layout(maxWidth: r.width - 6);
        tp.paint(canvas, Offset(r.left + 3, r.top + 3));
      }
    }
    canvas.drawRect(tum, Paint()
      ..color = const Color(0xFF9A9992)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1);
  }

  @override
  bool shouldRepaint(covariant _KesimBoyaci eski) => eski.parcalar != parcalar || eski.olcek != olcek;
}

// ======================================================================= malzeme ve işçilik maliyet dökümü
class MaliyetDokumu extends StatelessWidget {
  const MaliyetDokumu({super.key, required this.liste, this.ozet});
  final List<Map<String, dynamic>> liste;
  final Map<String, dynamic>? ozet;

  static const _baslik = TextStyle(color: gri, fontSize: 11.5, fontWeight: FontWeight.w700);

  String _birimFiyat(Map<String, dynamic> m) {
    final bf = m['birim_fiyat'] as num?;
    return bf == null ? '—' : '${tl(bf)}/${m['birim']}';
  }

  Widget _satir(Map<String, dynamic> m, bool dar) {
    final kalem = m['kalem'] as String;
    final ad = kalem.split(' (').first;
    final ek = kalem.contains(' (') ? kalem.substring(kalem.indexOf(' (') + 2).replaceFirst(RegExp(r'\)$'), '') : null;
    final miktar = Text('${ondalik(m['miktar'] as num, 3)} ${m['birim']}',
        textAlign: TextAlign.right, style: const TextStyle(fontSize: 12.5, color: gri));
    final birim = Text(_birimFiyat(m), textAlign: TextAlign.right, style: const TextStyle(fontSize: 12.5, color: gri));
    final tutar = Text(m['tutar'] == null ? '—' : tl(m['tutar'] as num),
        textAlign: TextAlign.right, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: lacivert));
    final adMetni = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(ad, style: const TextStyle(fontSize: 13)),
      if (ek != null) Text(ek, style: const TextStyle(fontSize: 11.5, color: gri)),
    ]);
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 7, horizontal: 10),
      decoration: const BoxDecoration(border: Border(top: BorderSide(color: cizgi))),
      child: dar
          ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              adMetni,
              const SizedBox(height: 3),
              Row(children: [
                Expanded(child: Text('${ondalik(m['miktar'] as num, 3)} ${m['birim']} × ${_birimFiyat(m)}',
                    style: const TextStyle(fontSize: 12, color: gri))),
                tutar,
              ]),
            ])
          : Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Expanded(child: adMetni),
              SizedBox(width: 92, child: miktar),
              SizedBox(width: 112, child: birim),
              SizedBox(width: 100, child: tutar),
            ]),
    );
  }

  Widget _grupBasligi(String metin, IconData ikon) => Container(
        color: zemin,
        padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 10),
        child: Row(children: [
          Icon(ikon, size: 15, color: lacivert),
          const SizedBox(width: 6),
          Text(metin, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5, color: lacivert)),
        ]),
      );

  Widget _toplam(String etiket, num tutar, {bool vurgulu = false}) => Container(
        padding: const EdgeInsets.symmetric(vertical: 7, horizontal: 10),
        decoration: BoxDecoration(
          color: vurgulu ? lacivert.withValues(alpha: 0.06) : null,
          border: const Border(top: BorderSide(color: cizgi)),
        ),
        child: Row(children: [
          Expanded(child: Text(etiket, style: TextStyle(fontSize: 13, fontWeight: vurgulu ? FontWeight.w800 : FontWeight.w600))),
          Text(tl(tutar), style: TextStyle(fontSize: vurgulu ? 14 : 13, fontWeight: FontWeight.w800, color: lacivert)),
        ]),
      );

  @override
  Widget build(BuildContext context) {
    final malzeme = liste.where((m) => (m['tur'] ?? 'malzeme') == 'malzeme').toList();
    final iscilik = liste.where((m) => m['tur'] == 'iscilik').toList();
    return LayoutBuilder(builder: (context, c) {
      final dar = c.maxWidth < 520;
      return Container(
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(borderRadius: BorderRadius.circular(10), border: Border.all(color: cizgi)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (!dar)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 7, horizontal: 10),
              child: Row(children: [
                Expanded(child: Text('KALEM', style: _baslik)),
                SizedBox(width: 92, child: Text('MİKTAR', textAlign: TextAlign.right, style: _baslik)),
                SizedBox(width: 112, child: Text('BİRİM FİYAT', textAlign: TextAlign.right, style: _baslik)),
                SizedBox(width: 100, child: Text('TUTAR', textAlign: TextAlign.right, style: _baslik)),
              ]),
            ),
          if (malzeme.isNotEmpty) ...[
            _grupBasligi('Malzemeler', Icons.inventory_2_outlined),
            for (final m in malzeme) _satir(m, dar),
            if (ozet != null) _toplam('Malzeme toplamı', ozet!['malzeme'] as num),
          ],
          if (iscilik.isNotEmpty) ...[
            _grupBasligi('İşçilik', Icons.handyman_outlined),
            for (final m in iscilik) _satir(m, dar),
            if (ozet != null) _toplam('İşçilik toplamı', ozet!['iscilik'] as num),
          ],
          if (ozet != null) _toplam('Malzeme + işçilik maliyeti', ozet!['toplam'] as num, vurgulu: true),
        ]),
      );
    });
  }
}
