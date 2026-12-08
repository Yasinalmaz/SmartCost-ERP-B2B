import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import '../ortak.dart';
import '../tema.dart';

/// Yönetici: özel ölçü fiyatlamasının birim maliyetleri ve yapay zekâ ölçek modelinin başarımı.
class OzelUretimAyarlari extends StatefulWidget {
  const OzelUretimAyarlari({super.key});

  @override
  State<OzelUretimAyarlari> createState() => _OzelUretimAyarlariState();
}

class _OzelUretimAyarlariState extends State<OzelUretimAyarlari> {
  Map<String, dynamic>? _veri;
  Object? _hata;
  bool _kaydediliyor = false;
  final Map<String, TextEditingController> _alanlar = {};
  final Map<String, double> _ilk = {};

  @override
  void initState() {
    super.initState();
    _yukle();
  }

  @override
  void dispose() {
    for (final c in _alanlar.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _verileriYerlestir(Map<String, dynamic> v) {
    for (final p in (v['parametreler'] as List<dynamic>).cast<Map<String, dynamic>>()) {
      final anahtar = p['anahtar'] as String;
      final deger = (p['deger'] as num).toDouble();
      _ilk[anahtar] = deger;
      (_alanlar[anahtar] ??= TextEditingController()).text = ondalik(deger, 2);
    }
    _veri = v;
    _hata = null;
  }

  Future<void> _yukle() async {
    try {
      final v = await Api.get('/admin/ozel-parametreler') as Map<String, dynamic>;
      if (mounted) setState(() => _verileriYerlestir(v));
    } catch (e) {
      if (mounted) setState(() => _hata = e);
    }
  }

  Future<void> _kaydet() async {
    final degisen = <String, double>{};
    for (final e in _alanlar.entries) {
      final v = double.tryParse(e.value.text.replaceAll(',', '.'));
      if (v == null || v < 0) {
        bildir(context, 'Geçersiz değer: ${e.key}', hata: true);
        return;
      }
      if ((v - (_ilk[e.key] ?? v)).abs() > 1e-9) degisen[e.key] = v;
    }
    if (degisen.isEmpty) {
      bildir(context, 'Değişiklik yok.');
      return;
    }
    setState(() => _kaydediliyor = true);
    try {
      final v = await Api.patch('/admin/ozel-parametreler', {'degerler': degisen}) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() => _verileriYerlestir(v));
      bildir(context, '${degisen.length} parametre güncellendi; fiyatlar yeni değerlerle hesaplanacak.');
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    } finally {
      if (mounted) setState(() => _kaydediliyor = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_hata != null) return HataGorunumu(hata: _hata, tekrarDene: _yukle);
    final v = _veri;
    if (v == null) return const Yukleniyor();
    final parametreler = (v['parametreler'] as List<dynamic>).cast<Map<String, dynamic>>();
    final gruplar = <String, List<Map<String, dynamic>>>{};
    for (final p in parametreler) {
      gruplar.putIfAbsent(p['grup'] as String, () => []).add(p);
    }
    final basarim = (v['model_basarimi'] as List<dynamic>).cast<Map<String, dynamic>>();

    return ListView(padding: const EdgeInsets.all(28), children: [
      Row(children: [
        const Expanded(
          child: Text(
            'Özel ölçü ürünlerinin fiyatlandırılmasında kullanılan birim maliyetler. '
            'Kaydettiğiniz anda tüm yeni teklifler bu değerlerle hesaplanır.',
            style: TextStyle(color: gri),
          ),
        ),
        const SizedBox(width: 16),
        FilledButton.icon(
          onPressed: _kaydediliyor ? null : _kaydet,
          icon: _kaydediliyor
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.save_outlined),
          label: const Text('Değişiklikleri Kaydet'),
        ),
      ]),
      const SizedBox(height: 20),
      Card(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Row(children: [
              Icon(Icons.auto_awesome, color: Color(0xFF2563EB)),
              SizedBox(width: 8),
              Text('Yapay zekâ ölçek modeli', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: lacivert)),
            ]),
            const SizedBox(height: 6),
            const Text(
              'fiyat = e^(seri seviyesi) × boyut^β. β her kategori için katalogdaki aynı serinin farklı ebatlarından öğrenilir. '
              'Ortalama hata: her ebat sırayla dışarıda bırakılıp kalan ebatlardan tahmin edilerek ölçülmüştür.',
              style: TextStyle(color: gri, fontSize: 12.5),
            ),
            const SizedBox(height: 10),
            LayoutBuilder(builder: (context, c) {
              return SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: BoxConstraints(minWidth: c.maxWidth),
                  child: DataTable(
                    headingRowColor: const WidgetStatePropertyAll(zemin),
                    columns: const [
                      DataColumn(label: Text('Kategori')),
                      DataColumn(label: Text('Seri sayısı'), numeric: true),
                      DataColumn(label: Text('Ölçek üssü β'), numeric: true),
                      DataColumn(label: Text('Ortalama hata'), numeric: true),
                    ],
                    rows: [
                      for (final b in basarim)
                        DataRow(cells: [
                          DataCell(Text(kategoriBilgi(b['kategori'] as String).ad)),
                          DataCell(Text('${b['model_sayisi']}')),
                          DataCell(Text(ondalik(b['beta'] as num, 3))),
                          DataCell(Rozet(
                            '%${ondalik(b['loo_mape'] as num, 1)}',
                            renk: (b['loo_mape'] as num) <= 5 ? yesil : sari,
                          )),
                        ]),
                    ],
                  ),
                ),
              );
            }),
          ]),
        ),
      ),
      for (final g in gruplar.entries) ...[
        const SizedBox(height: 18),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(g.key, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: lacivert)),
              const SizedBox(height: 12),
              Wrap(spacing: 16, runSpacing: 14, children: [
                for (final p in g.value)
                  SizedBox(
                    width: 300,
                    child: TextField(
                      controller: _alanlar[p['anahtar'] as String],
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
                      decoration: InputDecoration(
                        labelText: p['aciklama'] as String,
                        suffixText: p['birim'] as String,
                      ),
                    ),
                  ),
              ]),
            ]),
          ),
        ),
      ],
    ]);
  }
}
