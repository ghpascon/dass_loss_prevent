from smartx_rfid.devices import DeviceManager
from smartx_rfid.utils import TagList
from .integration import Integration
import asyncio
import logging
from datetime import datetime
from app.models.rfid import BlackList


class Controller:
	def __init__(self, devices: DeviceManager, tags: TagList, integration: Integration):
		self.box_info: dict = {}
		self.tags = tags
		self.devices = devices
		self.integration = integration
		self.trigger_data: dict = {}

	# [ EVENTS ]
	def on_event(self, name: str, event_type: str, event_data):
		# asyncio.create_task(
		# 	self.integration.on_event_integration(
		# 		name=name, event_type=event_type, event_data=event_data
		# 	)
		# )
		pass

	# [ Reading Events ]
	def on_start(self, device: str):
		pass

	def on_stop(self, device: str):
		pass

	# [ Tag Events ]
	def on_new_tag(self, tag: dict):
		# asyncio.create_task(self.integration.on_tag_integration(tag=tag))
		epc = tag.get('epc', '')
		if not epc:
			return

		# Keep callback sync and schedule DB check without blocking the event loop.
		asyncio.create_task(self.check_epc(tag=tag))

	def on_existing_tag(self, tag: dict):
		pass

	async def check_epc(self, tag: dict):
		epc = tag.get('epc', '')
		if len(epc) < 24:
			return
		if self.integration.db_manager is None:
			return
		try:
			with self.integration.db_manager.get_session() as session:
				data: BlackList = session.query(BlackList).filter_by(epc=epc).first()
				if data:
					logging.info(f'EPC {data.epc} is blacklisted.')
					asyncio.create_task(self.on_blacklist(tag=tag))
				else:
					logging.info(f'EPC {epc} is not blacklisted.')
		except Exception as e:
			logging.error(f'Error checking EPC in database: {e}')

	async def on_blacklist(self, tag: dict):
		device_name = tag.get('device', 'Unknown Device')
		epc = tag.get('epc', '')
		logging.info(f'EPC {epc} is blacklisted. Triggering alert.')

		success, data = await self.devices.write_gpo(
			device_name=device_name,
			pin=1,
			state=True,
		)
		if success:
			logging.info(f'GPO triggered successfully for device {device_name}.')
			self.trigger_data[device_name] = datetime.now()
		else:
			logging.error(f'Failed to trigger GPO for device {device_name}. Response: {data}')

	def turn_off_gpos(self):
		on_time = 3  # seconds
		for device_name, trigger_time in list(self.trigger_data.items()):
			if (datetime.now() - trigger_time).total_seconds() >= on_time:
				asyncio.create_task(
					self.devices.write_gpo(
						device_name=device_name,
						pin=1,
						state=False,
					)
				)
				logging.info(f'GPO turned off for device {device_name}.')
				del self.trigger_data[device_name]
