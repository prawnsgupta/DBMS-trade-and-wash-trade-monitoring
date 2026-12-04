// ===================================================================================
// Sentinel – MongoDB (NoSQL) query set for the lab test. Database: sentinel
// Run all:  powershell -ExecutionPolicy Bypass -File .\scripts\mongo.ps1 queries
// One by one: .\scripts\mongo.ps1 shell   then paste a line.
// First press "Sync from PostgreSQL" on the NoSQL page so case_files and audit_events have data.
// CRUD examples use a scratch collection (demo_watchlist) so real case files are not changed.
// ===================================================================================
const h = (t) => print('\n== ' + t);

h('N1  Collections and document counts');
db.getCollectionNames().forEach((c) => print(c + ': ' + db[c].countDocuments()));

h('N2  CREATE: insertOne and insertMany (flexible schema: documents differ in shape)');
db.demo_watchlist.drop();
db.demo_watchlist.insertOne({ trader: 'Harbor Point LLC', reason: 'wash ring', added: new Date(), tags: ['ring', 'tsla'] });
db.demo_watchlist.insertMany([
  { trader: 'Atlas Quant', reason: 'cancel spike', added: new Date(), cancels: { count: 6, window_s: 45 } },
  { trader: 'Cedar Ridge Trading', reason: 'self trade', added: new Date(), tags: ['aapl'] }
]);
printjson(db.demo_watchlist.find({}, { _id: 0 }).toArray());

h('N3  READ: find with a filter');
printjson(db.case_files.find({ status: 'OPEN' }, { _id: 1, rule_code: 1, symbol: 1 }).toArray());

h('N4  READ: projection, sort and limit');
printjson(db.case_files.find({}, { _id: 0, alert_id: 1, rule_code: 1, 'metric.value': 1 }).sort({ alert_id: -1 }).limit(3).toArray());

h('N5  Comparison and logical operators: $gte, $in, $or');
printjson(db.case_files.find({ $or: [{ 'metric.ratio': { $gte: 2 } }, { rule_code: { $in: ['WASH_RING', 'SELF_TRADE'] } }] }, { _id: 1, rule_code: 1, 'metric.ratio': 1 }).toArray());

h('N6  Query inside embedded documents and arrays (dot notation)');
printjson(db.case_files.find({ 'accounts.entity_group': 'NORTHSTAR' }, { _id: 1, 'accounts.trader_name': 1 }).toArray());

h('N7  $elemMatch: case files with an active restriction');
printjson(db.case_files.find({ restrictions: { $elemMatch: { active: true } } }, { _id: 1, 'restrictions.$': 1 }).toArray());

h('N8  $exists: case files that contain a wash ring');
printjson(db.case_files.find({ ring: { $exists: true } }, { _id: 1, 'ring.members': 1, 'ring.entity_groups': 1 }).toArray());

h('N9  UPDATE: $set, $inc and $push on the scratch collection');
db.demo_watchlist.updateOne({ trader: 'Atlas Quant' }, { $set: { reviewed: true }, $inc: { 'cancels.count': 1 } });
db.demo_watchlist.updateMany({}, { $push: { tags: 'reviewed-2026' } });
printjson(db.demo_watchlist.find({}, { _id: 0, trader: 1, reviewed: 1, cancels: 1, tags: 1 }).toArray());

h('N10 DELETE: deleteOne');
printjson(db.demo_watchlist.deleteOne({ trader: 'Cedar Ridge Trading' }));
print('remaining: ' + db.demo_watchlist.countDocuments());

h('N11 Aggregation $group: alerts per rule, with open count');
printjson(db.case_files.aggregate([
  { $group: { _id: '$rule_code', alerts: { $sum: 1 }, open: { $sum: { $cond: [{ $eq: ['$status', 'OPEN'] }, 1, 0] } } } },
  { $sort: { alerts: -1 } }
]).toArray());

h('N12 Aggregation $unwind: traders that appear in the most case files');
printjson(db.case_files.aggregate([
  { $unwind: '$accounts' },
  { $group: { _id: '$accounts.trader_name', cases: { $sum: 1 }, rules: { $addToSet: '$rule_code' } } },
  { $sort: { cases: -1 } }, { $limit: 5 }
]).toArray());

h('N13 Aggregation $lookup (join): open case files with their audit timeline');
printjson(db.case_files.aggregate([
  { $match: { status: 'OPEN' } },
  { $lookup: { from: 'audit_events', localField: 'alert_id', foreignField: 'alert_id', as: 'timeline' } },
  { $project: { _id: 1, rule_code: 1, events: { $size: '$timeline' } } }
]).toArray());

h('N14 Time-based aggregation on the audit log: events per type per day');
printjson(db.audit_events.aggregate([
  { $group: { _id: { type: '$type', day: { $dateToString: { format: '%Y-%m-%d', date: '$at' } } }, n: { $sum: 1 } } },
  { $sort: { '_id.day': -1, n: -1 } }
]).toArray());

h('N15 distinct and countDocuments');
printjson(db.case_files.distinct('symbol'));
print('open case files: ' + db.case_files.countDocuments({ status: 'OPEN' }));

h('N16 Indexes and query plan (explain)');
printjson(db.case_files.getIndexes().map((i) => i.name));
const plan = db.case_files.find({ status: 'OPEN', rule_code: 'WASH_CYCLE' }).explain('queryPlanner');
const wp = plan.queryPlanner.winningPlan.queryPlan || plan.queryPlanner.winningPlan; // Mongo 7 may nest it under queryPlan
print('winning plan stage: ' + wp.stage + (wp.inputStage ? ' / ' + wp.inputStage.stage + ' on index ' + wp.inputStage.indexName : ''));

h('N17 Text search over investigator notes and resolution notes');
printjson(db.case_files.find({ $text: { $search: 'layering spoofing wash' } }, { _id: 1, score: { $meta: 'textScore' } }).sort({ score: { $meta: 'textScore' } }).toArray());

db.demo_watchlist.drop();
print('\nDone.');
