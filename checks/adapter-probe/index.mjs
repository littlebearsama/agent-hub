// Only loaded inside the disposable sandbox. All method names and targets are fixed.
import {dispatchGatewayMethod as dispatch} from 'openclaw/plugin-sdk/gateway-method-runtime';
import {getGatewayRequestAuthorityV1} from 'openclaw/plugin-sdk/gateway-request-authority';

import {DatabaseSync} from 'node:sqlite';

const views = new Set(['office2d','office3d','tasks','sessions']);

export default {
  id: 'lab',
  register(api) {
    if (process.env.AGENTHUB_ISOLATED_PROBE !== '1' || process.env.HOME !== '/work/home') {
      throw Error('Test-only plugin. Run checks/adapter-probe/run.sh in its disposable sandbox.');
    }
    // Test-only data lives inside the private tmpfs. No viewer identity in parameters.
    const db = new DatabaseSync('/work/preferences.db');
    db.exec('create table if not exists preferences (profile text primary key, view text not null)');
    api.registerGatewayMethod('lab.home', ({respond}) => {
      const auth = getGatewayRequestAuthorityV1();
      auth.assertCurrent();
      const view = auth.personProfileId &&
        db.prepare('select view from preferences where profile = ?').get(auth.personProfileId)?.view;
      respond(true, {view: views.has(view) ? view : 'office2d'});
    }, {scope:'operator.read'});
    api.registerGatewayMethod('lab.remember', ({params,respond}) => {
      const auth = getGatewayRequestAuthorityV1();
      if (!auth?.personProfileId || !views.has(params.view) || Object.keys(params).length !== 1) {
        respond(false, undefined, {code:'INVALID_REQUEST', message:'Expected a known view only'});
        return;
      }
      auth.assertCurrent();
      db.prepare('insert or replace into preferences values (?, ?)').run(auth.personProfileId, params.view);
      respond(true, {saved:true});
    }, {scope:'operator.write'});

    api.registerGatewayMethod('lab.read', async ({respond}) => {
      const auth = getGatewayRequestAuthorityV1();
      auth.assertCurrent();
      const cards = await dispatch('workboard.cards.list', {boardId: 'alpha'});
      const sessions = await dispatch('workboard.sessionsBoard.read', {boardId: 'team'});
      auth.assertCurrent();
      respond(true, {
        profile: auth.personProfileId,
        scopes: auth.scopes,
        cards: cards.ok ? cards.payload.cards.length : null,
        sessions: sessions.ok ? sessions.payload.sessions.length : null,
      });
    }, {scope: 'operator.read'});

    // Synthetic owner assigns project membership. Never load this fixture in production.
    const members = new Map();
    api.registerGatewayMethod('lab.fixture', ({params, respond}) => {
      if (!params.reader) throw Error('Missing synthetic reader');
      members.set(params.reader, params.revoke ? [] : ['alpha']);
      respond(true, {ok:true});
    }, {scope:'operator.admin'});
    api.registerGatewayMethod('lab.snapshot', async ({params, respond}) => {
      const auth = getGatewayRequestAuthorityV1();
      const allowed = () => auth?.personProfileId && params.project === 'alpha'
        && members.get(auth.personProfileId)?.includes(params.project);
      const reject = () => respond(false, undefined, {code:'FORBIDDEN', message:'Project unavailable'});
      if (!allowed()) return reject();
      auth.assertCurrent();
      const cards = await dispatch('workboard.cards.list', {boardId:'alpha'});
      auth.assertCurrent();
      if (!allowed() || !cards.ok) return reject();
      // Only the first page of this fixture. Never forward boards, notes or raw gateway payloads.
      respond(true, {project:'alpha', tasks:cards.payload.cards
        .filter(c=>c.metadata?.automation?.boardId==='alpha')
        .map(c=>({id:c.id, status:c.status}))});
    }, {scope:'operator.read'});

    // Check that a read-only caller cannot gain write scope through a nested RPC.
    api.registerGatewayMethod('lab.checkWriteDenied', async ({respond}) => {
      const auth = getGatewayRequestAuthorityV1();
      if (auth?.scopes.length !== 1 || auth.scopes[0] !== 'operator.read') {
        throw Error('Requires the synthetic read-only viewer');
      }
      const result = await dispatch('workboard.boards.upsert', {
        id: 'should-not-exist', name: 'Negative fixture', kind: 'cards',
      });
      respond(true, {ok: result.ok, code: result.error?.code});
    }, {scope: 'operator.read'});
  },
};
