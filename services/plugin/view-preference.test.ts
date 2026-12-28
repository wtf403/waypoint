import {test,expect} from 'bun:test';
import {chooseView,hashView,viewName} from './web/apps-sdk-ui/src/view-preference';
test('only static view names can be restored',()=>{
 for(const v of ['today','goals','tasks','calendar','memory','health','learning'])expect(viewName(v)).toBe(v);
 for(const v of ['unknown','__proto__','memory?owner=private','goals#token','Today',null,{},42])expect(viewName(v)).toBeNull();
});
test('only exact static URL fragment overrides local preference',()=>{
 expect(chooseView('#view=calendar','goals')).toBe('calendar');
 expect(chooseView('#view=memory&owner=private','goals')).toBe('goals');
 expect(hashView('#view=%67oals')).toBeNull();
 expect(chooseView('#external-anchor','tasks')).toBe('tasks');
 expect(chooseView(null,'unknown')).toBe('today');
});
