from agentdeploy.models import Agent, Deployment, Instance, new_id, utcnow
from agentdeploy.store import Store


def test_store_roundtrip(tmp_path):
    store = Store(tmp_path / "test.db")
    agent = Agent(id=new_id("agent"), name="a1", created_at=utcnow())
    store.save_agent(agent)
    assert store.get_agent(agent.id).name == "a1"
    assert store.get_agent_by_name("a1").id == agent.id
    assert len(store.list_agents()) == 1

    dep = Deployment(id=new_id("dep"), agent_id=agent.id, replicas=2,
                     created_at=utcnow(), updated_at=utcnow())
    store.save_deployment(dep)
    inst = Instance(id=new_id("inst"), deployment_id=dep.id, index=0)
    store.save_instance(inst)
    assert store.list_instances(dep.id)[0].id == inst.id

    store.delete_instance(inst.id)
    assert store.list_instances(dep.id) == []
    store.close()
