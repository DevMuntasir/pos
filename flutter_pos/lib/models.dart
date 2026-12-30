typedef Json = Map<String, dynamic>;

double amount(dynamic value) => double.tryParse('$value') ?? 0;

class CartLine {
  CartLine(this.product, {this.batch, this.qty = 1, this.discount = 0});
  final Json product;
  final Json? batch;
  double qty;
  double discount;
  String get code => product['item_code'] as String;
  String get key => '$code:${batch?['batch_no'] ?? ''}';
  double get rate => amount(batch?['rate'] ?? product['rate']);
  double get available => amount(batch?['qty'] ?? product['qty']);
  double get total => rate * qty * (1 - discount / 100);
  Json toJson() => {
    'product': product,
    'batch': batch,
    'qty': qty,
    'discount': discount,
  };
  Json toApi() => {
    'item_code': code,
    'batch_no': batch?['batch_no'],
    'qty': qty,
    'discount_percentage': discount,
  };
  factory CartLine.fromJson(Json data) => CartLine(
    Json.from(data['product']),
    batch: data['batch'] == null ? null : Json.from(data['batch']),
    qty: amount(data['qty']),
    discount: amount(data['discount']),
  );
}
